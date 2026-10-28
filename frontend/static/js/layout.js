document.addEventListener("DOMContentLoaded", function () {

    loadComponent(
        "../components/sidebar.html",
        "sidebar-container"
    );

    loadComponent(
        "../components/header.html",
        "header-container"
    );

});


function loadComponent(file, containerId) {

    fetch(file)
        .then(response => {

            if (!response.ok) {
                throw new Error("Failed to load " + file);
            }

            return response.text();
        })

        .then(data => {

            document.getElementById(containerId).innerHTML = data;

            if (containerId === "sidebar-container") {
                setupSidebar();
            }

            if (containerId === "header-container") {
                setupHeader();
            }

        })

        .catch(error => {
            console.error(error);
        });
}


function setupSidebar() {

    const currentPage =
        window.location.pathname
            .split("/")
            .pop()
            .replace(".html", "");

    const navItems =
        document.querySelectorAll(".nav-item");

    navItems.forEach(item => {

        if (item.dataset.page === currentPage) {
            item.classList.add("active");
        }

    });


    const menuButton =
        document.getElementById("menu-btn");

    if (menuButton) {

        menuButton.addEventListener("click", function () {

            document
                .querySelector(".sidebar")
                .classList.toggle("mobile-open");

        });

    }

}


function setupHeader() {

    const currentPage =
        window.location.pathname
            .split("/")
            .pop()
            .replace(".html", "");

    const pageNames = {

        dashboard: "Dashboard",

        "new-customer":
            "Basic Declaration",

        "customer-details":
            "Customer Details",

        "jewellery-details":
            "Jewellery Details",

        review:
            "Review Transaction",

        "basic-declaration":
            "Basic Declaration",

        "kyc-declaration":
            "KYC Declaration",

        records:
            "Customers & Records",

        settings:
            "Settings"

    };


    const pageName =
        pageNames[currentPage] || "Dashboard";


    const breadcrumb =
        document.getElementById("breadcrumb-page");

    if (breadcrumb) {
        breadcrumb.textContent = pageName;
    }


    document.title =
        pageName + " | Jewellery Management";
}


function logout() {

    const confirmLogout =
        confirm("Are you sure you want to logout?");

    if (confirmLogout) {
        window.location.href = "../index.html";
    }

}
