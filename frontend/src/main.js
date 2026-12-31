import Alpine from "alpinejs";
import htmx from "htmx.org";

import "@fontsource-variable/schibsted-grotesk";
import "./styles.css";

window.Alpine = Alpine;
window.htmx = htmx;

function showNotice(message) {
  const notice = document.querySelector("#notice-template").content.cloneNode(true);
  notice.querySelector("[data-notice-message]").textContent = message;
  document.querySelector("#notices").append(notice);
}

// The "Add photos" button, plus drag and drop anywhere on the page.
Alpine.data("uploader", () => ({
  dragging: false,
  uploading: false,
  percent: 0,

  get label() {
    if (!this.uploading) return "Add photos";
    return this.percent < 100 ? `Uploading ${this.percent}%` : "Finishing…";
  },

  dragOver(event) {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    this.dragging = true;
  },

  dragLeave(event) {
    // relatedTarget is null only when the pointer leaves the window itself.
    if (!event.relatedTarget) this.dragging = false;
  },

  drop(event) {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    this.dragging = false;
    if (this.uploading) return;
    this.$refs.input.files = event.dataTransfer.files;
    this.submit();
  },

  submit() {
    if (this.$refs.input.files.length) this.$root.requestSubmit();
  },

  start() {
    this.percent = 0;
    this.uploading = true;
  },

  progress({ loaded, total }) {
    if (total) this.percent = Math.round((loaded / total) * 100);
  },

  finish({ successful }) {
    this.uploading = false;
    this.$root.reset();
    if (successful) {
      document.querySelector("#search-input").value = "";
    } else {
      showNotice("The upload didn't go through. Check your connection, or try fewer photos at once.");
    }
  },
}));

// Full-size view. Opens from any [data-photo] button and steps through the
// photos in whatever order the page currently shows them.
Alpine.data("lightbox", () => ({
  buttons: [],
  index: 0,
  photo: {},

  openFrom(event) {
    const button = event.target.closest("[data-photo]");
    if (!button) return;
    this.buttons = [...document.querySelectorAll("[data-photo]")];
    this.show(this.buttons.indexOf(button));
    this.$root.showModal();
  },

  show(index) {
    this.index = index;
    const { src, description, text, date } = this.buttons[index].dataset;
    this.photo = { src, description, text, date };
  },

  step(offset) {
    const next = this.index + offset;
    if (next >= 0 && next < this.buttons.length) this.show(next);
  },
}));

document.addEventListener("htmx:afterRequest", ({ detail }) => {
  if (!detail.successful && detail.elt.id === "search-form") {
    showNotice("The search didn't go through. Check your connection and try again.");
  }
});

Alpine.start();
