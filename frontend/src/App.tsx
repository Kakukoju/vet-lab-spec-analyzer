import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom';
import BaselineCalculatorPage from './pages/BaselineCalculatorPage';
import CurveFittingPage from './pages/CurveFittingPage';
import UncertaintyAnalysisPage from './pages/UncertaintyAnalysisPage';
import ComparisonPage from './pages/ComparisonPage';
import CatalogBrowserPage from './pages/CatalogBrowserPage';
import DataEntryPage from './pages/DataEntryPage';

function App() {
  return (
    <BrowserRouter>
      <div className="skyla-app">
        <header className="skyla-header">
          <img src="/skylaflower.png" alt="Skyla logo" className="skyla-logo" />
          <div>
            <div className="skyla-brand">SKYLA</div>
            <div className="skyla-subtitle">Vet Lab Spec Analyzer</div>
          </div>
        </header>
        <nav className="skyla-nav" aria-label="Main navigation">
          <NavLink to="/">Baseline</NavLink>
          <NavLink to="/curve-fitting">Curve Fitting</NavLink>
          <NavLink to="/uncertainty">Uncertainty</NavLink>
          <NavLink to="/comparison">Comparison</NavLink>
          <NavLink to="/catalog">Catalog</NavLink>
          <NavLink to="/data-entry">Data Entry</NavLink>
        </nav>
        <main className="skyla-main">
          <Routes>
            <Route path="/" element={<BaselineCalculatorPage />} />
            <Route path="/curve-fitting" element={<CurveFittingPage />} />
            <Route path="/uncertainty" element={<UncertaintyAnalysisPage />} />
            <Route path="/comparison" element={<ComparisonPage />} />
            <Route path="/catalog" element={<CatalogBrowserPage />} />
            <Route path="/data-entry" element={<DataEntryPage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}

export default App;
