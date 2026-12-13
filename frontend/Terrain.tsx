/** Pre-rendered, custom landscape. No drawing or pixel processing on page load. */
export function Terrain() {
  return (
    <img
      alt=""
      className="terrain"
      width="1800"
      height="960"
      fetchPriority="high"
      src="/lookout.webp"
    />
  );
}
