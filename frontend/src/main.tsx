import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { loadConfig } from "./config";
import { WalletController } from "./state/controller";
import { App } from "./ui/App";
import { ControllerContext } from "./ui/hooks";
import "./ui/wallet.css";

const container = document.getElementById("web3-root");
if (container) {
  try {
    const controller = new WalletController(loadConfig());
    void controller.init();
    createRoot(container).render(
      <StrictMode>
        <ControllerContext.Provider value={controller}>
          <App />
        </ControllerContext.Provider>
      </StrictMode>,
    );
  } catch (error) {
    container.textContent = error instanceof Error ? error.message : "The wallet could not start.";
  }
}
