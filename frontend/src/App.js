import "@/App.css";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import Analyzer from "@/pages/Analyzer";
import { Toaster } from "sonner";

function App() {
  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Analyzer />} />
        </Routes>
      </BrowserRouter>
      <Toaster theme="dark" position="bottom-right" toastOptions={{ style: { borderRadius: 0 } }} />
    </div>
  );
}

export default App;
