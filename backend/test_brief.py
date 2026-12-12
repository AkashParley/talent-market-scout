from types import SimpleNamespace
from unittest.mock import Mock
from market import analyse
from brief import build_brief, markdown, EditorialChoice


def sample(n, paid):
    jobs = [
        dict(
            title="Data Analyst",
            company=f"Company {i}",
            description="SQL",
            url=f"https://example.org/{i}",
            minimum=10000 + i * 100,
            predicted=i >= paid,
        )
        for i in range(n)
    ]
    return dict(
        plan=SimpleNamespace(role="Data Analyst", location="Boston"),
        request="Data Analyst, Boston",
        jobs=jobs,
        market=analyse(jobs, "us"),
        attempts=1,
    )


def test_band_and_sources():
    b = build_brief(sample(60, 15), True)
    assert "10,350" in b.recommendations.salary_band
    assert b.recommendations.salary_band in markdown(b)
    assert all(
        len(i.source_ids) == i.supporting_postings
        and set(i.source_ids) <= set(range(1, 61))
        for i in b.insights
    )
    for n, paid in [(60, 14), (61, 15), (0, 0)]:
        assert (
            "Insufficient"
            in build_brief(sample(n, paid), True).recommendations.salary_band
        )


def test_model_choice():
    llm = Mock()
    invoke = llm.with_structured_output.return_value.invoke
    invoke.return_value = EditorialChoice(highlight_index=1, skill_indices=[0])
    b = build_brief(sample(30, 0), True, llm)
    assert "SQL appears" in b.summary
    invoke.return_value = EditorialChoice(highlight_index=999, skill_indices=[100])
    assert (
        "selection failed"
        in build_brief(sample(30, 0), True, llm).run_notes.assumptions[-1]
    )
