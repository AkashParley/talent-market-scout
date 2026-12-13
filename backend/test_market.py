from market import analyse, annual_pay, Extraction, Row
from datetime import datetime, timezone
from unittest.mock import Mock


def posting(**kwargs):
    return dict(
        company="A",
        title="Developer",
        description="Postgres PostgreSQL SQL AWS AWS",
        **kwargs,
    )


def test_pay():
    jobs = [posting(minimum=x, predicted="0") for x in [10, 20, 30, 40]]
    jobs += [posting(minimum=500, predicted=1), posting()]
    data = analyse(jobs, "us")
    assert data.median_pay == 25 and data.middle_half == [17.5, 32.5]
    assert len(data.salaries) == 4
    assert (
        annual_pay(
            posting(minimum=20, maximum=30, period="hourly", predicted=False), "USD"
        )
        == 52000
    )
    assert (
        annual_pay(posting(minimum=100, currency="EUR", predicted=False), "USD") is None
    )


def test_batches():
    model = Mock()

    def answer(messages):
        import json

        return Extraction(
            rows=[
                Row(index=int(i), skills=["PostgreSQL", "Postgres", "Rust"])
                for i in json.loads(messages[1][1])
            ]
        )

    invoke = model.with_structured_output.return_value.invoke
    invoke.side_effect = answer
    data = analyse([posting()] * 201, "gb", model)
    assert invoke.call_count == 11
    assert len(data.skills) == 1 and data.skills[0].postings == list(range(1, 202))
    assert data.skills[0].name == "PostgreSQL"


def test_fallback():
    model = Mock()
    model.with_structured_output.return_value.invoke.side_effect = ValueError
    data = analyse(
        [
            posting(created=datetime.now(timezone.utc).timestamp()),
            posting(created="bad"),
        ],
        "",
        model,
    )
    assert data.fallback_batches == 1 and data.recent == [1] and data.dated == 1
    assert data.median_pay is None
    assert all(s.postings == [1, 2] for s in data.skills)


def test_empty_model_skills_use_title():
    model = Mock()
    model.with_structured_output.return_value.invoke.return_value = Extraction(
        rows=[Row(index=1, skills=[])]
    )
    data = analyse([dict(title="Java Developer", company="A")], "us", model)
    assert data.fallback_batches == 1 and data.skills[0].name == "Java"
