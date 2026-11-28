import { Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import Bond from './pages/Bond';
import Claim from './pages/Claim';
import Create from './pages/Create';
import Docs from './pages/Docs';
import Guide from './pages/Guide';
import Home from './pages/Home';
import NotFound from './pages/NotFound';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="new" element={<Create />} />
        <Route path="bond/:id" element={<Bond />} />
        <Route path="claim" element={<Claim />} />
        <Route path="guide" element={<Guide />} />
        <Route path="docs" element={<Docs />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
