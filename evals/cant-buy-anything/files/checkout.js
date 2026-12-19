let shipping = "standard";

function pickShipping(kind) {
  shipping = kind;
  document.querySelectorAll(".ship").forEach((el) => el.classList.remove("selected"));
  event.currentTarget.classList.add("selected");
}

function pay() {
  const number = document.querySelector("[name=cardnumber]").value.replace(/\s/g, "");
  const err = document.querySelector(".card-error");
  if (number.length < 12) {
    err.textContent = "Please check your card number.";
    return;
  }
  err.textContent = "";
  alert("Paid with " + shipping + " shipping");
}
