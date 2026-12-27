import React from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
function App() {
  return <main><header><span className="eyebrow">DELLIVERY AI RECOVERY</span><h1>Operations workspace</h1></header>
    <section className="panel"><h2>Frontend foundation</h2>
      <p>Customer chat and the operations console will live here. Shipment decisions, customer-data validation and TMS operations remain on the backend.</p>
      <p className="muted">API integration will be enabled after authenticated operator and customer endpoints are defined.</p>
    </section></main>;
}
createRoot(document.getElementById("root")!).render(<React.StrictMode><App/></React.StrictMode>);
