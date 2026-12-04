import { Router } from "express";
import subsidies from "../data/subsidies.json";

// Subsidiya kalkulyatoru: yalnız AKİA qaydalarından qurulmuş subsidies.json (scripts/gen_subsidies.py).
// Şəxsi məlumat yoxdur; heç bir istifadəçi məlumatı qəbul edilmir və saxlanılmır.
export const subsidiesRouter = Router();

subsidiesRouter.get("/subsidies", (_req, res) => {
  res.set("Cache-Control", "public, max-age=3600");
  res.json(subsidies);
});
