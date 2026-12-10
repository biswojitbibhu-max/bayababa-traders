
console.log("Shop Management System loaded successfully.");




function calculateBill() {
    const lines = document.querySelectorAll(".bill-line");
    let subtotal = 0;
    let tax = 0;

    lines.forEach((line) => {
        const select = line.querySelector(".product-select");
        const quantityInput = line.querySelector(".quantity");
        const option = select.options[select.selectedIndex];

        const price = Number(option?.dataset.price || 0);
        const gstRate = Number(option?.dataset.gst || 0);
        const quantity = Number(quantityInput.value || 0);

        const lineSubtotal = price * quantity;
        const lineTax = lineSubtotal * gstRate / 100;

        subtotal += lineSubtotal;
        tax += lineTax;

        line.querySelector(".line-total").textContent =
            `Line total: ₹${(lineSubtotal + lineTax).toFixed(2)}`;
    });

    const discount = Number(document.getElementById("discount").value || 0);
    const total = Math.max(0, subtotal - discount + tax);
    const paid = Number(document.getElementById("amount_paid").value || 0);

    document.getElementById("subtotal").textContent = `₹${subtotal.toFixed(2)}`;
    document.getElementById("tax").textContent = `₹${tax.toFixed(2)}`;
    document.getElementById("discount-view").textContent = `₹${discount.toFixed(2)}`;
    document.getElementById("total").textContent = `₹${total.toFixed(2)}`;
    document.getElementById("balance-preview").textContent =
        `Remaining balance: ₹${(total - paid).toFixed(2)}`;
}

document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("bill-items");
    const addButton = document.getElementById("add-line");

    if (!container || !addButton) return;

    addButton.addEventListener("click", () => {
        const firstLine = container.querySelector(".bill-line");
        const newLine = firstLine.cloneNode(true);

        newLine.querySelector(".product-select").selectedIndex = 0;
        newLine.querySelector(".quantity").value = "1";
        newLine.querySelector(".line-total").textContent = "Line total: ₹0.00";

        container.appendChild(newLine);
        calculateBill();
    });

    container.addEventListener("change", calculateBill);
    container.addEventListener("input", calculateBill);

    document.getElementById("discount").addEventListener("input", calculateBill);
    document.getElementById("amount_paid").addEventListener("input", calculateBill);

    container.addEventListener("click", (event) => {
        if (event.target.classList.contains("remove-line")) {
            const lines = container.querySelectorAll(".bill-line");

            if (lines.length > 1) {
                event.target.closest(".bill-line").remove();
                calculateBill();
            }
        }
    });

    calculateBill();
});




document.addEventListener("DOMContentLoaded", function () {
    const slides = document.querySelectorAll(".hero-slide");
    const dots = document.querySelectorAll(".slider-dots .dot");

    if (!slides.length) return;

    let currentSlide = 0;
    let sliderTimer;

    function showSlide(index) {
        slides[currentSlide].classList.remove("active");
        if (dots[currentSlide]) {
            dots[currentSlide].classList.remove("active");
        }

        currentSlide = index;

        slides[currentSlide].classList.remove("active");

        // Restart the text animations on every slide.
        void slides[currentSlide].offsetWidth;

        slides[currentSlide].classList.add("active");

        if (dots[currentSlide]) {
            dots[currentSlide].classList.add("active");
        }
    }

    function nextSlide() {
        showSlide((currentSlide + 1) % slides.length);
    }

    function startSlider() {
        clearInterval(sliderTimer);
        sliderTimer = setInterval(nextSlide, 6000);
    }

    dots.forEach((dot, index) => {
        dot.addEventListener("click", function () {
            showSlide(index);
            startSlider();
        });
    });

    startSlider();
});
