function saveNote() {
  localStorage.setItem("note", document.getElementById("note").innerHTML);
}
document.getElementById("note").innerHTML = localStorage.getItem("note") || "";
