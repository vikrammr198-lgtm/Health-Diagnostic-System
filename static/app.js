// static/app.js
document.addEventListener("DOMContentLoaded", () => {
    const messages = document.querySelectorAll(".messages li");
    if (messages.length > 0) {
        setTimeout(() => {
            messages.forEach(m => m.remove());
        }, 4000);
    }
});