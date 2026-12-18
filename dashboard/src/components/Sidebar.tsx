import { NavLink } from "react-router-dom";
import markUrl from "../assets/rescuepulse-mark.svg";
import { useAuth } from "../auth/AuthContext";

const dispatcherLinks = [
  { to: "/", label: "Overview", icon: "▦", end: true },
  { to: "/incidents", label: "Active incidents", icon: "⌁" },
  { to: "/ambulances", label: "Ambulances", icon: "＋" },
  { to: "/hospitals", label: "Hospitals", icon: "⌂" },
  { to: "/history", label: "Rescue history", icon: "◷" },
];

export function Sidebar() {
  const { user } = useAuth();
  const links = user?.role === "hospital"
    ? [{ to: "/hospital", label: "Hospital operations", icon: "⌂", end: true }]
    : [
        ...dispatcherLinks,
        ...(user?.role === "admin"
          ? [{ to: "/hospital-accounts", label: "Hospital accounts", icon: "＋" }]
          : []),
      ];

  return (
    <aside className="sidebar">
      <a className="brand" href="/" aria-label="RescuePulse AI home">
        <img className="brand-symbol" src={markUrl} alt="" />
        <span className="brand-copy">
          <strong>RescuePulse</strong>
          <small>RESPONSE CENTER</small>
        </span>
      </a>
      <div className="sidebar-section-label">WORKSPACE</div>
      <nav className="nav-list" aria-label="Main navigation">
        {links.map((link) => (
          <NavLink
            key={link.to}
            to={link.to}
            end={"end" in link ? link.end : false}
            className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
          >
            <span className="nav-icon" aria-hidden="true">{link.icon}</span>
            <span>{link.label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar-bottom">
        <div className="shift-card">
          <span className="shift-indicator" />
          <div><strong>{user?.role === "hospital" ? "Hospital workspace" : "Response desk"}</strong><small>{user?.role === "hospital" ? "Operations portal" : "Dispatcher workspace"}</small></div>
        </div>
        <div className="user-card">
          <div className="avatar">{user?.full_name.slice(0, 2).toUpperCase() ?? "RP"}</div>
          <div><strong>{user?.full_name ?? "Authenticated user"}</strong><small>{user?.role ?? "Role unavailable"}</small></div>
        </div>
      </div>
    </aside>
  );
}

