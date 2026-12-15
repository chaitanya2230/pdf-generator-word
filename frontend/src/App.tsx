import React, { useEffect, useState } from "react";
import { api } from "./api/client";
import { Layout } from "./components/Layout";
import { BulkGeneration } from "./pages/BulkGeneration";
import { CreateDocument } from "./pages/CreateDocument";
import { Dashboard } from "./pages/Dashboard";
import { GeneratedDocuments } from "./pages/GeneratedDocuments";
import { GenerationHistory } from "./pages/GenerationHistory";
import { Settings } from "./pages/Settings";
import { TemplateLibrary } from "./pages/TemplateLibrary";
import { WorkOrderBulk } from "./pages/WorkOrderBulk";
import { WorkOrderCreate } from "./pages/WorkOrderCreate";
import { WorkOrderHistory } from "./pages/WorkOrderHistory";
import type { HealthInfo, NavPage } from "./types";

export function App() {
  const [activePage, setActivePage] = useState<NavPage>("dashboard");
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setHealth(h);
        setHealthError(false);
      })
      .catch(() => {
        setHealth(null);
        setHealthError(true);
      });
  }, []);

  const renderPage = () => {
    switch (activePage) {
      case "dashboard":
        return <Dashboard onNavigate={setActivePage} />;
      case "create":
        return <CreateDocument health={health} />;
      case "templates":
        return <TemplateLibrary />;
      case "bulk":
        return <BulkGeneration health={health} />;
      case "documents":
        return <GeneratedDocuments />;
      case "history":
        return <GenerationHistory />;
      case "wo-create":
        return <WorkOrderCreate />;
      case "wo-bulk":
        return <WorkOrderBulk />;
      case "wo-history":
        return <WorkOrderHistory />;
      case "settings":
        return <Settings health={health} />;
    }
  };

  return (
    <Layout activePage={activePage} onNavigate={setActivePage} health={health} healthError={healthError}>
      {renderPage()}
    </Layout>
  );
}

export default App;
