// Methodology page: water in the header, and contents that stay open on wide screens.
import { field } from "./field.js";
import { followLight } from "./ui.js";

field(document.querySelector("#head-field"));
followLight();
const wide = matchMedia("(min-width: 51.3125em)");
const contents = document.querySelector("#contents");
const sync = () => { contents.open = wide.matches; };
wide.addEventListener("change", sync);
sync();
