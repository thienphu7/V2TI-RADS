// What each system draws in the findings column (kept apart from index.js, which tests load without JSX):
//   ExamHead     a bar above every section, for a system that gives the whole exam one category
//   LesionScore  the score of the selected lesion, above its rows
//   pointsOf     (lesion, field definition) => the points a row shows
// Each is optional.
import { radsOf } from "./index.js";
import * as lungrads from "./lungrads/panels.jsx";
import * as pack from "./pack/panels.jsx";
import * as tirads from "./tirads/panels.jsx";

const PANELS = { tirads, lungrads, pirads: pack, birads: pack, lirads: pack, orads: pack };

/** The panels of the report's system. */
export const panelsOf = (report) => PANELS[radsOf(report).id] ?? {};
