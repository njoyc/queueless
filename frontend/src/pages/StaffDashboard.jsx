import { useCallback, useEffect, useState } from "react";
import api from "../services/api";
import { useAuth } from "../context/AuthContext";

function StaffDashboard() {
  const { user } = useAuth();
  const [services, setServices] = useState([]);
  const [queues, setQueues] = useState({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState({});
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    try {
      const organizationsResponse = await api.get("/organizations/");
      const visibleOrganizations = organizationsResponse.data.filter(
        (organization) => user?.role === "admin" || organization.id === user?.organization_id
      );
      const serviceLists = await Promise.all(visibleOrganizations.map(async (organization) => {
        const response = await api.get(`/organizations/${organization.id}/services`);
        return response.data;
      }));
      const serviceList = serviceLists.flat();

      setServices(serviceList);

      const queueResults = await Promise.all(
        serviceList.map(async (service) => {
          const response = await api.get(`/queue/${service.id}/status`);
          return [service.id, response.data];
        })
      );

      setQueues(Object.fromEntries(queueResults));
      setError("");
    } catch (err) {
      setError(
        err.response?.data?.detail || "Failed to load staff dashboard."
      );
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    // Load remote dashboard data when this route mounts.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadDashboard();
  }, [loadDashboard]);

  async function callNext(serviceId) {
    setBusy((prev) => ({ ...prev, [serviceId]: "calling" }));
    setError("");

    try {
      await api.post(`/queue/${serviceId}/next`);
      await loadDashboard();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Could not call the next customer."
      );
    } finally {
      setBusy((prev) => ({ ...prev, [serviceId]: null }));
    }
  }

  async function completeEntry(serviceId, entryId) {
    setBusy((prev) => ({ ...prev, [serviceId]: "completing" }));
    setError("");

    try {
      await api.post(`/queue/entry/${entryId}/complete`);
      await loadDashboard();
    } catch (err) {
      setError(
        err.response?.data?.detail || "Could not complete the queue entry."
      );
    } finally {
      setBusy((prev) => ({ ...prev, [serviceId]: null }));
    }
  }

  if (loading) {
    return (
      <section className="dashboard-page">
        <p>Loading staff dashboard...</p>
      </section>
    );
  }

  return (
    <section className="dashboard-page">
      <div className="dashboard-header">
        <p className="eyebrow">STAFF CONSOLE</p>
        <h1>Manage live queues.</h1>
        <p>
          Call customers, track active queues, and complete appointments in
          real time.
        </p>
      </div>

      {error && <div className="auth-error">{error}</div>}

      <div className="dashboard-grid">
        {services.map((service) => {
          const queue = queues[service.id];
          const isBusy = busy[service.id];

          return (
            <div className="dashboard-card" key={service.id}>
              <span className="dashboard-icon">
                {String(service.id).padStart(2, "0")}
              </span>

              <h2>{service.name}</h2>

              <div className="staff-stats">
                <div>
                  <span>WAITING</span>
                  <strong>{queue?.waiting_count ?? 0}</strong>
                </div>

                <div>
                  <span>NOW SERVING</span>
                  <strong>{queue?.current_token ?? "—"}</strong>
                </div>
              </div>

              {queue?.current_entry_id ? (
                <button
                  className="nav-button"
                  onClick={() =>
                    completeEntry(service.id, queue.current_entry_id)
                  }
                  disabled={isBusy}
                >
                  {isBusy === "completing"
                    ? "Completing..."
                    : "Complete Current →"}
                </button>
              ) : (
                <button
                  className="nav-button"
                  onClick={() => callNext(service.id)}
                  disabled={isBusy || queue?.waiting_count === 0}
                >
                  {isBusy === "calling" ? "Calling..." : "Call Next →"}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export default StaffDashboard;
