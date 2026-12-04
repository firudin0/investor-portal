import { Router } from "express";
import publicData from "../data/public-data.json";

// Indicator progress: read ONLY from public-data.json (whitelisted aggregates, no personal data).
export const indicatorsRouter = Router();

indicatorsRouter.get("/indicators", (_req, res) => {
  res.json(publicData);
});
