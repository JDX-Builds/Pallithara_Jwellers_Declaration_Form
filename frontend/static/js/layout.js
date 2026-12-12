document.addEventListener("DOMContentLoaded", function () {

    // Keep the sidebar closed whenever a page is first opened or refreshed.
    // The menu button is the only action that opens it.
    document.body.classList.add("sidebar-collapsed");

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


}

// The header and sidebar are loaded asynchronously, so use delegated events.
// The same handler supports desktop and mobile layouts.
function isMobileLayout() {
    return window.matchMedia("(max-width: 768px)").matches;
}

function closeSidebar() {
    const sidebar = document.querySelector(".sidebar");
    if (!sidebar) return;

    if (isMobileLayout()) {
        sidebar.classList.remove("mobile-open");
    } else {
        document.body.classList.add("sidebar-collapsed");
    }

    document.getElementById("menu-btn")?.setAttribute("aria-expanded", "false");
}

document.addEventListener("click", function (event) {
    const menuButton = event.target.closest("#menu-btn");
    const sidebar = document.querySelector(".sidebar");

    if (!sidebar) return;

    if (menuButton) {
        event.preventDefault();

        if (isMobileLayout()) {
            sidebar.classList.toggle("mobile-open");
            menuButton.setAttribute(
                "aria-expanded",
                String(sidebar.classList.contains("mobile-open"))
            );
        } else {
            document.body.classList.toggle("sidebar-collapsed");
            menuButton.setAttribute(
                "aria-expanded",
                String(!document.body.classList.contains("sidebar-collapsed"))
            );
        }
        return;
    }

    // A click inside the sidebar must not close it.
    if (event.target.closest(".sidebar")) return;

    // Close the sidebar when the user clicks anywhere outside it.
    if (isMobileLayout() && sidebar.classList.contains("mobile-open")) {
        closeSidebar();
    } else if (!isMobileLayout() && !document.body.classList.contains("sidebar-collapsed")) {
        closeSidebar();
    }
});

// Escape also closes an open sidebar for keyboard users.
document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
        const sidebar = document.querySelector(".sidebar");
        if (!sidebar) return;

        if (isMobileLayout() && sidebar.classList.contains("mobile-open")) {
            closeSidebar();
        } else if (!isMobileLayout() && !document.body.classList.contains("sidebar-collapsed")) {
            closeSidebar();
        }
    }
});

function setupHeader() {

    const sidebar = document.querySelector(".sidebar");
    const menuButton = document.getElementById("menu-btn");
    if (menuButton) {
        const expanded = window.matchMedia("(max-width: 768px)").matches
            ? Boolean(sidebar?.classList.contains("mobile-open"))
            : !document.body.classList.contains("sidebar-collapsed");
        menuButton.setAttribute("aria-expanded", String(expanded));
    }

    const currentPage =
        window.location.pathname
            .split("/")
            .pop()
            .replace(".html", "");

    const pageNames = {

        home: "Home",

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

        admin:
            "Admin",

        "admin-login":
            "Admin Login"
    };


    const pageName =
        pageNames[currentPage] || "Dashboard";


    const breadcrumb =
        document.getElementById("breadcrumb-page");

    // Show the branch (set once in the first-run window) in the header.
    const chip = document.getElementById("branch-chip");
    const config = window.PallitharaConfig && window.PallitharaConfig.getConfig();
    if (chip && config) {
        chip.textContent = config.branchName + " · " + config.shortForm;
        chip.hidden = false;
    }

    if (breadcrumb) {
        breadcrumb.textContent = pageName;
    }


    document.title =
        pageName + " | Jewellery Management";

    setupProfileMenu();
}

/* ---------- Admin profile menu (top bar) ---------- */
// Session is written by admin-login.html: { token, username, name, expiresAt }.
// This only decides what the menu shows; the backend is what really enforces access.
function getAdminSession() {
    try {
        const s = JSON.parse(sessionStorage.getItem("pallitharaAdmin") || "null");
        if (s && s.token && (!s.expiresAt || s.expiresAt > Date.now())) return s;
    } catch (error) { /* ignore */ }
    return null;
}

function setupProfileMenu() {
    const btn = document.getElementById("profile-btn");
    const menu = document.getElementById("profile-dropdown");
    const label = document.getElementById("profile-label");
    if (!btn || !menu || !label) return;

    const session = getAdminSession();
    menu.innerHTML = "";

    if (session) {
        label.textContent = session.name || session.username || "Admin";
        const head = document.createElement("div");
        head.className = "profile-head";
        head.innerHTML = "<small>Signed in as</small><strong></strong>";
        head.querySelector("strong").textContent = session.name || session.username || "Admin";
        const page = document.createElement("a");
        page.href = "admin.html";
        page.textContent = "Admin Page";
        const out = document.createElement("button");
        out.type = "button";
        out.textContent = "Logout";
        out.addEventListener("click", () => {
            if (window.PallitharaAPI && window.PallitharaAPI.adminLogout) {
                window.PallitharaAPI.adminLogout();
                return;
            }
            sessionStorage.removeItem("pallitharaAdmin");
            window.location.href = "admin-login.html";
        });
        menu.append(head, page, out);
    } else {
        label.textContent = "Admin";
        const login = document.createElement("a");
        login.href = "admin-login.html";
        login.textContent = "Admin Login";
        menu.append(login);
    }

    const setOpen = open => {
        menu.hidden = !open;
        btn.setAttribute("aria-expanded", String(open));
    };
    btn.addEventListener("click", event => {
        event.stopPropagation();
        setOpen(menu.hidden);
    });
    document.addEventListener("click", event => {
        if (!event.target.closest("#profile-menu")) setOpen(false);
    });
    document.addEventListener("keydown", event => {
        if (event.key === "Escape") setOpen(false);
    });
}
