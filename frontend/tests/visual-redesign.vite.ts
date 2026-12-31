import { defineConfig } from "vite";

// The full-app fixture intentionally changes the displayed URL to exercise
// real routing. A development HMR reload would lose that fixture and mount the
// unmocked app. Review tests therefore use a dedicated server without HMR.
export default defineConfig({ server: { hmr: false } });
