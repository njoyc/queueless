import { useEffect, useState } from "react";
import api from "../services/api";

function AdminDashboard() {
  const [organizations, setOrganizations] = useState([]);
  const [servicesByOrganization, setServicesByOrganization] = useState({});
  const [organizationName, setOrganizationName] = useState("");
  const [organizationDescription, setOrganizationDescription] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [serviceName, setServiceName] = useState("");
  const [serviceDescription, setServiceDescription] = useState("");
  const [duration, setDuration] = useState("30");
  const [price, setPrice] = useState("0");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function loadAdminData() {
    try {
      const response = await api.get("/organizations/");
      const organizationList = response.data;
      const lists = await Promise.all(
        organizationList.map(async (organization) => {
          const services = await api.get(`/organizations/${organization.id}/services`);
          return [organization.id, services.data];
        })
      );
      setOrganizations(organizationList);
      setServicesByOrganization(Object.fromEntries(lists));
      setOrganizationId((current) => current || String(organizationList[0]?.id || ""));
      setError("");
    } catch (err) {
      setError(err.response?.data?.detail || "Could not load organization data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    // Load the admin's organization and service catalogue on entry.
    // oxlint-disable-next-line react/set-state-in-effect
    void loadAdminData();
  }, []);

  async function createOrganization(event) {
    event.preventDefault();
    setBusy("organization");
    setError("");
    setSuccess("");
    try {
      const response = await api.post("/organizations/", {
        name: organizationName,
        description: organizationDescription || null,
      });
      setOrganizationName("");
      setOrganizationDescription("");
      setOrganizationId(String(response.data.id));
      setSuccess("Organization created.");
      await loadAdminData();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create organization.");
    } finally {
      setBusy("");
    }
  }

  async function createService(event) {
    event.preventDefault();
    setBusy("service");
    setError("");
    setSuccess("");
    try {
      await api.post(`/organizations/${organizationId}/services`, {
        name: serviceName,
        description: serviceDescription || null,
        duration_minutes: Number(duration),
        price: Number(price),
      });
      setServiceName("");
      setServiceDescription("");
      setSuccess("Service added to the catalogue.");
      await loadAdminData();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not create service.");
    } finally {
      setBusy("");
    }
  }

  async function deactivateService(serviceId) {
    setBusy(`service-${serviceId}`);
    setError("");
    setSuccess("");
    try {
      await api.delete(`/services/${serviceId}`);
      setSuccess("Service deactivated.");
      await loadAdminData();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not deactivate service.");
    } finally {
      setBusy("");
    }
  }

  if (loading) {
    return <section className="dashboard-page"><p>Loading admin console...</p></section>;
  }

  return (
    <section className="dashboard-page">
      <div className="dashboard-header">
        <p className="eyebrow">ADMIN CONSOLE</p>
        <h1>Manage your service directory.</h1>
        <p>Create organizations and services. Staff accounts are assigned to one organization.</p>
      </div>

      {error && <div className="auth-error">{error}</div>}
      {success && <div className="success-message">{success}</div>}

      <div className="appointment-layout">
        <div className="dashboard-card appointment-form-card">
          <span className="dashboard-icon">ORG</span>
          <h2>New organization</h2>
          <form className="auth-form" onSubmit={createOrganization}>
            <label>Organization name
              <input value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} maxLength={100} required />
            </label>
            <label>Description
              <textarea value={organizationDescription} onChange={(event) => setOrganizationDescription(event.target.value)} rows={3} />
            </label>
            <button className="nav-button" disabled={busy === "organization"}>
              {busy === "organization" ? "Creating..." : "Create organization"}
            </button>
          </form>
        </div>

        <div className="dashboard-card appointment-form-card">
          <span className="dashboard-icon">SERVICE</span>
          <h2>Add a service</h2>
          <form className="auth-form" onSubmit={createService}>
            <label>Organization
              <select value={organizationId} onChange={(event) => setOrganizationId(event.target.value)} required disabled={!organizations.length}>
                {organizations.map((organization) => (
                  <option key={organization.id} value={organization.id}>{organization.name}</option>
                ))}
              </select>
            </label>
            <label>Service name
              <input value={serviceName} onChange={(event) => setServiceName(event.target.value)} maxLength={100} required />
            </label>
            <label>Description
              <textarea value={serviceDescription} onChange={(event) => setServiceDescription(event.target.value)} rows={3} />
            </label>
            <label>Duration (minutes)
              <input type="number" min="1" max="1440" value={duration} onChange={(event) => setDuration(event.target.value)} required />
            </label>
            <label>Price (₹)
              <input type="number" min="0" step="0.01" value={price} onChange={(event) => setPrice(event.target.value)} required />
            </label>
            <button className="nav-button" disabled={busy === "service" || !organizations.length}>
              {busy === "service" ? "Adding..." : "Add service"}
            </button>
          </form>
        </div>
      </div>

      <div className="section-heading">
        <p className="eyebrow">DIRECTORY</p>
        <h2>Organizations and services</h2>
      </div>
      {organizations.length === 0 ? (
        <div className="dashboard-card"><h2>No organizations yet.</h2><p>Create one to start your service directory.</p></div>
      ) : (
        <div className="dashboard-grid">
          {organizations.map((organization) => (
            <article className="dashboard-card" key={organization.id}>
              <span className="dashboard-icon">ORG {organization.id}</span>
              <h2>{organization.name}</h2>
              <p>{organization.description || "No description provided."}</p>
              {(servicesByOrganization[organization.id] || []).length === 0 ? (
                <p>No active services.</p>
              ) : (
                <div className="appointment-list">
                  {servicesByOrganization[organization.id].map((service) => (
                    <div className="appointment-card" key={service.id}>
                      <h3>{service.name}</h3>
                      <p>{service.duration_minutes} min · ₹{service.price}</p>
                      <button className="cancel-button" disabled={busy === `service-${service.id}`} onClick={() => deactivateService(service.id)}>
                        {busy === `service-${service.id}` ? "Deactivating..." : "Deactivate"}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export default AdminDashboard;
