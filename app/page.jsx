export default async function HomePage({ searchParams }) {
  const params = await searchParams;
  const tab = typeof params?.tab === "string" ? params.tab : "";
  const frameSrc = tab ? `/legacy/index.html?tab=${encodeURIComponent(tab)}` : "/legacy/index.html";

  return (
    <main className="app-frame">
      <iframe
        className="legacy-frame"
        src={frameSrc}
        title="Hanasui Insights Dashboard"
      />
    </main>
  );
}
