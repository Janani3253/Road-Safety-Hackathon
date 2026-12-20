export function PlaceholderPage({ name }: { name: string }) {
  return (
    <section className="panel placeholder-panel">
      <div className="empty-state">
        <div className="empty-icon">◈</div>
        <h3>{name} data is not available</h3>
        <p>This section is not connected to an operational API yet. No resource availability or response history is being fabricated.</p>
      </div>
    </section>
  );
}

