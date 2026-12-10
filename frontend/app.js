const API = window.AIRPORT_API_BASE || "/api";

let token = localStorage.getItem("airport_token") || "";
let role = localStorage.getItem("airport_role") || "";
let pageRequest = 0;
let loginName = localStorage.getItem("airport_login") || "Гость";

const titles = {
    dashboard: "Центр управления",
    flights: "Табло рейсов",
    operations: "Управление рейсами",
    passengers: "Пассажиры",
    checkin: "Регистрация пассажиров",
    tickets: "Мои билеты",
    profile: "Личный кабинет",
    baggage: "Багаж",
    security: "Досмотр безопасности",
    claims: "Претензии по багажу",
    reports: "Аналитика",
    admin: "Администрирование"
};

const roleNames = {
    DISPATCHER: "Диспетчер",
    CHECKIN_AGENT: "Агент регистрации",
    SECURITY_INSPECTOR: "Инспектор безопасности",
    PASSENGER: "Пассажир",
    DB_ADMIN: "Администратор БД"
};

const $ = (selector) => document.querySelector(selector);
const expiredSessionMessage = "Сессия завершилась. Войдите снова.";


// ============================================================
// API И АВТОРИЗАЦИЯ
// ============================================================

async function api(path, opts = {}, responseType = "json") {
    const requestToken = token;
    const headers = {
        "Content-Type": "application/json",
        ...(opts.headers || {})
    };

    if (requestToken && path !== "/auth/login") {
        headers.Authorization = `Bearer ${requestToken}`;
    }

    const response = await fetch(API + path, {
        ...opts,
        headers
    });

    if (response.status === 401 && requestToken && path !== "/auth/login") {
        if (requestToken === token) {
            clearSession();
            toast(expiredSessionMessage);
            $("#login-form input").focus();
        }
        throw new Error(expiredSessionMessage);
    }

    if (response.ok && responseType === "backup") {
        if (!response.headers.get("Content-Type")?.includes("application/octet-stream")) {
            throw new Error("Сервер не вернул файл резервной копии");
        }
        return response.blob();
    }

    if (response.ok && responseType === "blob") {
        if (!response.headers.get("Content-Type")?.includes("application/pdf")) {
            throw new Error("Сервер не вернул PDF. Обновите API и повторите попытку.");
        }
        return response.blob();
    }

    let data = {};

    try {
        data = await response.json();
    } catch {
        // Ответ не содержит JSON.
    }

    if (!response.ok) {
        const detail = Array.isArray(data?.detail)
            ? data.detail.map(({ loc, msg }) => `${loc.at(-1)}: ${msg}`).join(". ")
            : data?.detail;
        throw new Error(detail || "Ошибка запроса");
    }

    return data;
}

function toast(message) {
    const element = $("#toast");

    element.textContent = message;
    element.classList.add("show");

    setTimeout(() => {
        element.classList.remove("show");
    }, 2800);
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

function setSession(data) {
    token = data.access_token;
    role = data.role;
    loginName = data.login;

    localStorage.setItem("airport_token", token);
    localStorage.setItem("airport_role", role);
    localStorage.setItem("airport_login", loginName);

    refreshShell();
}

function clearSession() {
    token = "";
    role = "";
    loginName = "Гость";

    localStorage.removeItem("airport_token");
    localStorage.removeItem("airport_role");
    localStorage.removeItem("airport_login");

    refreshShell();
}

function refreshShell() {
    $("#login-panel").hidden = !!token;
    $("#logout").hidden = !token;
    $("#login-link").hidden = !!token;

    $("#user-name").textContent = loginName;
    $("#user-role").textContent =
        roleNames[role] || "Публичный доступ";

    $("#avatar").textContent =
        (loginName[0] || "Г").toUpperCase();

    document.querySelectorAll("[data-roles]").forEach((link) => {
        const allowedRoles = link.dataset.roles.split(",");
        link.hidden = !token || !allowedRoles.includes(role);
    });

    if (token) {
        showPage("dashboard");
    } else {
        showPage("flights");
    }
}


// ============================================================
// ТАБЛИЦЫ И СТАТУСЫ
// ============================================================

function table(headers, rows) {
    if (!rows.length) {
        return '<div class="empty">Нет данных для отображения</div>';
    }

    return `
        <div class="table-scroll" tabindex="0" role="region" aria-label="Таблица данных">
        <table>
            <thead>
                <tr>
                    ${headers.map((header) => `<th scope="col">${header}</th>`).join("")}
                </tr>
            </thead>

            <tbody>
                ${rows.join("")}
            </tbody>
        </table>
        </div>
    `;
}

function statusLabel(value) {
    const labels = {
        PLANNED: "По расписанию",
        CHECKIN_OPEN: "Регистрация",
        BOARDING: "Посадка",
        DEPARTED: "Вылетел",
        ARRIVED: "Прибыл",
        COMPLETED: "Завершён",
        DELAYED: "Задержан",
        CANCELLED: "Отменён",
        PASSED: "Пройден",
        REJECTED: "Отказ",
        SECONDARY_CHECK: "Повторный досмотр",
        NEW: "Новая",
        REVIEW: "На рассмотрении",
        APPROVED: "Одобрена",
        PAID: "Выплачена",
        BOOKED: "Забронирован",
        CHECKED_IN: "Зарегистрирован",
        BOARDED: "На борту",
        ACCEPTED: "Принят",
        LOADED: "Загружен",
        DELIVERED: "Выдан",
        LOST: "Потерян",
        DAMAGED: "Повреждён"
    };

    return labels[value] || value;
}

function status(value) {
    return `
        <span class="status ${escapeHtml(value)}">
            ${escapeHtml(statusLabel(value))}
        </span>
    `;
}


// ============================================================
// ПЕРЕКЛЮЧЕНИЕ СТРАНИЦ
// ============================================================

async function showPage(page) {
    const protectedPages = [
        "dashboard",
        "operations",
        "passengers",
        "checkin",
        "tickets",
        "profile",
        "baggage",
        "security",
        "claims",
        "reports",
        "admin"
    ];

    if (protectedPages.includes(page) && !token) {
        toast("Для доступа необходимо авторизоваться");
        return;
    }

    const link = document.querySelector(
        `nav a[data-page="${page}"]`
    );

    if (link && link.dataset.roles) {
        const allowedRoles = link.dataset.roles.split(",");

        if (!token || !allowedRoles.includes(role)) {
            toast("Недостаточно прав для доступа к разделу");
            return;
        }
    }

    const request = ++pageRequest;
    $("#login-panel").hidden = !!token;
    $("#page-title").textContent =
        titles[page] || "Аэропорт";

    document.querySelectorAll("nav a").forEach((navLink) => {
        const active = navLink.dataset.page === page;
        navLink.classList.toggle("active", active);
        if (active) navLink.setAttribute("aria-current", "page");
        else navLink.removeAttribute("aria-current");
    });

    const content = $("#content");
    content.hidden = false;
    content.innerHTML = '<div class="panel empty">Загрузка…</div>';

    try {

        // ----------------------------------------------------
        // ТАБЛО РЕЙСОВ
        // ----------------------------------------------------

        if (page === "flights") {
            const rows = await api("/flights");

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="panel flight-board">
                    <div class="panel-head">
                        <div>
                            <h3>Вылеты и прибытия</h3>
                            <p>Актуальное расписание аэропорта</p>
                        </div>


                    </div>

                    <div class="toolbar">
                        <input
                            id="flight-search"
                            type="search"
                            aria-label="Поиск рейсов"
                            placeholder="Поиск по рейсу или направлению"
                        >

                        <button
                            class="outline"
                            onclick="showPage('flights')"
                        >
                            Обновить
                        </button>
                    </div>

                    <div id="flight-table">
                        ${flightTable(rows)}
                    </div>
                </div>
            `;

            const search = $("#flight-search");
            const statusFilter = document.createElement("select");
            statusFilter.setAttribute("aria-label", "Фильтр по статусу рейса");
            statusFilter.add(new Option("Все статусы", ""));
            for (const value of new Set(rows.map(flight => flight.status))) {
                statusFilter.add(new Option(statusLabel(value), value));
            }
            search.after(statusFilter);
            const filterFlights = () => {
                const query =
                    $("#flight-search").value.trim().toLowerCase();

                const filteredRows = rows.filter((flight) =>
                    (
                        `${flight.flight_no} ${flight.origin} ${flight.destination}`
                    ).toLowerCase().includes(query) &&
                    (!statusFilter.value || flight.status === statusFilter.value)
                );

                $("#flight-table").innerHTML =
                    flightTable(filteredRows);
            };
            search.oninput = filterFlights;
            statusFilter.onchange = filterFlights;

        // ----------------------------------------------------
        // ГЛАВНАЯ ПАНЕЛЬ
        // ----------------------------------------------------

        } else if (page === "dashboard") {
            const [rows, data] = await Promise.all([
                api("/flights"),
                role === "PASSENGER" ? null : api("/reports/summary")
            ]);
            const upcoming = rows.filter(flight => new Date(flight.departure) >= Date.now());

            if (request !== pageRequest) return;

            content.innerHTML = `
                ${data ? `<div class="stats">
                    ${stat(
                        "Всего рейсов",
                        data.flights,
                        "Расписание аэропорта"
                    )}

                    ${stat(
                        "Пассажиры",
                        data.passengers,
                        "Зарегистрировано в системе"
                    )}

                    ${stat(
                        "Единиц багажа",
                        data.baggage,
                        "Обработано"
                    )}

                    ${stat(
                        "Претензии",
                        data.claims,
                        "Обращения пассажиров"
                    )}
                </div>` : ""}

                <div class="panel flight-board">
                    <div class="panel-head">
                        <div>
                            <h3>Ближайшие рейсы</h3>
                            <p>Оперативная сводка</p>
                        </div>

                        <button
                            class="outline"
                            onclick="showPage('flights')"
                        >
                            Все рейсы
                        </button>
                    </div>

                    ${flightTable(upcoming.slice(0, 8))}
                </div>
            `;

        // ----------------------------------------------------
        // УПРАВЛЕНИЕ РЕЙСАМИ
        // ----------------------------------------------------

        } else if (page === "operations") {
            // Загружаем справочники из базы данных
            const [airlines, airports, flights] = await Promise.all([
                api("/airlines"),
                api("/airports"),
                api("/flights")
            ]);

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <div>
                            <h3>Создание рейса</h3>
                            <p>Выберите авиакомпанию, самолёт и аэропорты</p>
                        </div>
                    </div>

                    <form id="flight-form" class="field-grid">

                        <div class="field">
                            <label for="airline-select">Авиакомпания</label>
                            <select
                                id="airline-select"
                                name="airline_id"
                                required
                            >
                                <option value="">Выберите авиакомпанию</option>
                                ${airlines.map(a => `
                                    <option value="${a.id}">
                                        ${escapeHtml(a.name)}
                                        (${escapeHtml(a.iata_code)})
                                    </option>
                                `).join("")}
                            </select>
                        </div>

                        <div class="field">
                            <label for="aircraft-select">Самолёт</label>
                            <select
                                id="aircraft-select"
                                name="aircraft_id"
                                required
                                disabled
                            >
                                <option value="">Сначала выберите авиакомпанию</option>
                            </select>
                        </div>

                        <div class="field">
                            <label for="departure-airport">
                                Аэропорт вылета
                            </label>
                            <select
                                id="departure-airport"
                                name="departure_airport_id"
                                required
                            >
                                <option value="">Выберите аэропорт</option>
                                ${airports.map(a => `
                                    <option value="${a.id}">
                                        ${escapeHtml(a.name)}
                                        — ${escapeHtml(a.city)}
                                        (${escapeHtml(a.iata_code)})
                                    </option>
                                `).join("")}
                            </select>
                        </div>

                        <div class="field">
                            <label for="arrival-airport">
                                Аэропорт прибытия
                            </label>
                            <select
                                id="arrival-airport"
                                name="arrival_airport_id"
                                required
                            >
                                <option value="">Выберите аэропорт</option>
                                ${airports.map(a => `
                                    <option value="${a.id}">
                                        ${escapeHtml(a.name)}
                                        — ${escapeHtml(a.city)}
                                        (${escapeHtml(a.iata_code)})
                                    </option>
                                `).join("")}
                            </select>
                        </div>

                        <div class="field">
                            <label>Номер рейса</label>
                            <input
                                name="flight_no"
                                aria-label="Например, SU123" placeholder="Например, SU123"
                                required
                            >
                        </div>

                        <div class="field">
                            <label>Город вылета</label>
                            <input
                                id="flight-origin"
                                name="origin"
                                aria-label="Выберите аэропорт вылета" placeholder="Выберите аэропорт вылета"
                                readonly
                                required
                            >
                        </div>

                        <div class="field">
                            <label>Город назначения</label>
                            <input
                                id="flight-destination"
                                name="destination"
                                aria-label="Выберите аэропорт прибытия" placeholder="Выберите аэропорт прибытия"
                                readonly
                                required
                            >
                        </div>

                        <div class="field">
                            <label>Дата и время вылета</label>
                            <input
                                name="scheduled_departure"
                                type="datetime-local"
                                required
                            >
                        </div>

                        <div class="field">
                            <label>Дата и время прибытия</label>
                            <input
                                name="scheduled_arrival"
                                type="datetime-local"
                                required
                            >
                        </div>

                        <div class="form-actions">
                            <button
                                class="primary"
                                type="submit"
                                id="create-flight-button"
                            >
                                Создать рейс
                            </button>
                        </div>

                    </form>
                </div>

                <div class="panel">
                    <h3>Изменение статуса рейса</h3>

                    <form id="status-form" class="toolbar">
                        <select name="flight_id" aria-label="Рейс" required>
                            <option value="">Выберите рейс</option>
                            ${flights.map(flight => `
                                <option value="${flight.id}">
                                    ${escapeHtml(flight.flight_no)} · ${escapeHtml(flight.origin)} — ${escapeHtml(flight.destination)}
                                </option>
                            `).join("")}
                        </select>

                        <select name="new_status" aria-label="Новый статус">
                            ${[
                                "PLANNED",
                                "CHECKIN_OPEN",
                                "BOARDING",
                                "DEPARTED",
                                "ARRIVED",
                                "COMPLETED",
                                "DELAYED",
                                "CANCELLED"
                            ].map(value => `
                                <option value="${value}">
                                    ${statusLabel(value)}
                                </option>
                            `).join("")}
                        </select>

                        <button class="primary">
                            Сохранить статус
                        </button>
                    </form>
                </div>
            `;

            const airlineSelect = $("#airline-select");
            const aircraftSelect = $("#aircraft-select");
            const departureSelect = $("#departure-airport");
            const arrivalSelect = $("#arrival-airport");

            // Загружаем самолёты выбранной авиакомпании
            let aircraftRequest = 0;
            async function updateAircraft() {
                const request = ++aircraftRequest;
                aircraftSelect.innerHTML =
                    '<option value="">Загрузка самолётов...</option>';

                aircraftSelect.disabled = true;

                const airlineId = airlineSelect.value;

                if (!airlineId) {
                    aircraftSelect.innerHTML =
                        '<option value="">Сначала выберите авиакомпанию</option>';
                    return;
                }

                try {
                    const aircraft = await api(
                        `/aircraft?airline_id=${encodeURIComponent(airlineId)}`
                    );

                    if (request !== aircraftRequest) return;

                    if (!aircraft.length) {
                        aircraftSelect.innerHTML =
                            '<option value="">У этой авиакомпании нет самолётов</option>';

                        return;
                    }

                    aircraftSelect.innerHTML = `
                        <option value="">Выберите самолёт</option>
                        ${aircraft.map(a => `
                            <option value="${a.id}">
                                ${escapeHtml(a.model)}
                                — ${escapeHtml(a.registration_no)}
                                (${a.seat_capacity} мест)
                            </option>
                        `).join("")}
                    `;

                    aircraftSelect.disabled = false;

                } catch (error) {
                    if (request !== aircraftRequest) return;
                    aircraftSelect.innerHTML =
                        '<option value="">Ошибка загрузки самолётов</option>';

                    toast(error.message);
                }
            }

            // При выборе авиакомпании обновляем список самолётов
            airlineSelect.onchange = updateAircraft;

            // Автоматически подставляем города из аэропортов
            function updateCities() {
                const departure = airports.find(
                    a => String(a.id) === departureSelect.value
                );

                const arrival = airports.find(
                    a => String(a.id) === arrivalSelect.value
                );

                $("#flight-origin").value =
                    departure ? departure.city : "";

                $("#flight-destination").value =
                    arrival ? arrival.city : "";

                const sameAirport =
                    departureSelect.value &&
                    departureSelect.value === arrivalSelect.value;

                departureSelect.setCustomValidity(
                    sameAirport
                        ? "Аэропорты вылета и прибытия должны различаться"
                        : ""
                );

                arrivalSelect.setCustomValidity(
                    sameAirport
                        ? "Выберите другой аэропорт прибытия"
                        : ""
                );
            }

            departureSelect.onchange = updateCities;
            arrivalSelect.onchange = updateCities;

            $("#flight-form").onsubmit = submitFlight;
            $("#status-form").onsubmit = submitStatus;


        // ----------------------------------------------------
        // ПАССАЖИРЫ
        // ----------------------------------------------------

        } else if (page === "passengers") {
            const rows = await api("/passengers");

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Пассажиры</h3>

                        <button
                            class="outline"
                            onclick="showPage('passengers')"
                        >
                            Обновить
                        </button>
                    </div>

                    ${["CHECKIN_AGENT", "DB_ADMIN"].includes(role) ? `<form id="passenger-form" class="toolbar">
                        <input
                            name="full_name"
                            aria-label="ФИО" placeholder="ФИО"
                            required
                        >

                        <input
                            name="passport_no"
                            aria-label="Номер паспорта" placeholder="Номер паспорта"
                            required
                        >

                        <input
                            name="email"
                            type="email"
                            aria-label="E-mail" placeholder="E-mail"
                        >

                        <input
                            name="phone"
                            aria-label="Телефон" placeholder="Телефон"
                        >

                        <button class="primary">
                            Добавить
                        </button>
                    </form>` : ""}

                    <div class="toolbar">
                        <input id="passenger-search" type="search" aria-label="Поиск пассажиров" placeholder="Поиск по ФИО или паспорту">
                    </div>
                    <div id="passenger-table">
                        ${passengerTable(rows)}
                    </div>
                </div>
            `;

            if ($("#passenger-form")) $("#passenger-form").onsubmit = submitPassenger;
            $("#passenger-search").oninput = (event) => {
                const query = event.target.value.trim().toLowerCase();
                $("#passenger-table").innerHTML = passengerTable(rows.filter(passenger =>
                    `${passenger.full_name} ${passenger.passport_no}`.toLowerCase().includes(query)
                ));
            };

        // ----------------------------------------------------
        // РЕГИСТРАЦИЯ НА РЕЙС
        // ----------------------------------------------------

        } else if (page === "checkin") {
            const rows = await api("/tickets");

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Регистрация на рейс</h3>
                        <p>
                            Назначение места и выпуск посадочного талона
                        </p>
                    </div>

                    <form id="checkin-form" class="toolbar">
                        <select name="ticket_id" aria-label="Билет" required>
                            <option value="">Выберите билет</option>
                            ${rows.filter(ticket => ticket.status === "BOOKED").map(ticket => `
                                <option value="${ticket.id}">${escapeHtml(ticket.ticket_no)}</option>
                            `).join("")}
                        </select>

                        <input
                            name="seat_no"
                            aria-label="Место, например 12A" placeholder="Место, например 12A"
                            required
                        >

                        <button class="primary">
                            Зарегистрировать
                        </button>
                    </form>

                    ${table(
                        [
                            "ID",
                            "Билет",
                            "Пассажир ID",
                            "Рейс ID",
                            "Место",
                            "Статус"
                        ],
                        rows.map((ticket) => `
                            <tr>
                                <td>${ticket.id}</td>
                                <td>${escapeHtml(ticket.ticket_no)}</td>
                                <td>${ticket.passenger_id}</td>
                                <td>${ticket.flight_id}</td>
                                <td>${escapeHtml(ticket.seat_no || "—")}</td>
                                <td>${status(ticket.status)}</td>
                            </tr>
                        `)
                    )}
                </div>
            `;

            $("#checkin-form").onsubmit = submitCheckin;

        // ----------------------------------------------------
        // БАГАЖ
        // ----------------------------------------------------

        } else if (page === "profile") {
            const profile = await api("/passenger/profile");
            if (request !== pageRequest) return;
            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <div>
                            <h3>Данные пассажира</h3>
                            <p>Эти сведения нужны для онлайн-регистрации на рейс. Для учебного проекта используйте тестовые данные.</p>
                        </div>
                    </div>
                    <form id="passenger-profile-form" class="field-grid">
                        <label class="field">ФИО
                            <input name="full_name" value="${escapeHtml(profile.full_name)}" autocomplete="name" minlength="3" maxlength="160" required>
                        </label>
                        <label class="field">Электронная почта
                            <input type="email" name="email" value="${escapeHtml(profile.email)}" autocomplete="email" maxlength="120" required>
                        </label>
                        <label class="field">Телефон
                            <input type="tel" name="phone" value="${escapeHtml(profile.phone)}" autocomplete="tel" minlength="7" maxlength="30" required>
                        </label>
                        <label class="field">Серия и номер паспорта
                            <input name="passport_no" value="${escapeHtml(profile.passport_no)}" autocomplete="off" minlength="5" maxlength="30" required>
                        </label>
                        <div class="form-actions">
                            <button class="primary">Сохранить данные</button>
                        </div>
                    </form>
                </div>
            `;
            $("#passenger-profile-form").onsubmit = async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const button = form.querySelector("button");
                button.disabled = true;
                try {
                    await api("/passenger/profile", {
                        method: "PUT",
                        body: JSON.stringify(Object.fromEntries(new FormData(form)))
                    });
                    toast("Данные пассажира сохранены");
                } catch (error) {
                    toast(error.message);
                } finally {
                    button.disabled = false;
                }
            };
        } else if (page === "tickets") {
            const [tickets, flights, profile] = await Promise.all([
                api("/tickets"), api("/flights"), api("/passenger/profile")
            ]);
            if (request !== pageRequest) return;
            const flightNumbers = new Map(flights.map(flight => [flight.id, flight.flight_no]));
            const futureFlights = flights.filter(flight => Date.parse(flight.departure) > Date.now());
            const bookable = futureFlights.filter(flight => ["PLANNED", "CHECKIN_OPEN"].includes(flight.status));
            const openFlights = new Set(futureFlights.filter(flight => flight.status === "CHECKIN_OPEN").map(flight => flight.id));
            const eligible = tickets.filter(ticket => ticket.status === "BOOKED" && openFlights.has(ticket.flight_id));
            content.innerHTML = `
                <div class="panel">
                    <h3>Бронирование билета</h3>
                    <form id="book-ticket" class="toolbar">
                        <select name="flight_id" aria-label="Рейс" required>
                            <option value="">${bookable.length ? "Выберите рейс" : "Нет рейсов для бронирования"}</option>
                            ${bookable.map(flight => `<option value="${flight.id}">
                                ${escapeHtml(flight.flight_no)} · ${escapeHtml(flight.origin)} — ${escapeHtml(flight.destination)}
                                · ${new Date(flight.departure).toLocaleString("ru-RU")}
                            </option>`).join("")}
                        </select>
                        <select name="travel_class" aria-label="Класс обслуживания">
                            <option value="ECONOMY">Эконом</option>
                            <option value="BUSINESS">Бизнес</option>
                        </select>
                        <button class="primary" ${bookable.length ? "" : "disabled"}>Забронировать</button>
                    </form>
                </div>
                <div class="panel">
                    <h3>Мои билеты</h3>
                    ${!profile.complete ? `
                        <p class="muted">Для онлайн-регистрации укажите ФИО, почту, телефон и паспорт.</p>
                        <button class="outline" type="button" id="open-passenger-profile">Заполнить личный кабинет</button>
                    ` : eligible.length ? `
                        <form id="online-checkin" class="toolbar">
                            <select name="ticket_id" aria-label="Билет для онлайн-регистрации" required>
                                <option value="">Выберите билет</option>
                                ${eligible.map(ticket => `<option value="${ticket.id}">
                                    ${escapeHtml(ticket.ticket_no)} · ${escapeHtml(flightNumbers.get(ticket.flight_id))}
                                </option>`).join("")}
                            </select>
                            <input name="seat_no" placeholder="Место, например 12A" aria-label="Место" maxlength="5" required>
                            <button class="primary">Зарегистрироваться</button>
                        </form>
                    ` : '<p class="muted">Онлайн-регистрация появится, когда диспетчер откроет регистрацию на ваш рейс.</p>'}
                    ${table(["Номер билета", "Рейс", "Место", "Статус", "Посадочный талон"], tickets.map(ticket => `
                        <tr>
                            <td>${escapeHtml(ticket.ticket_no)}</td>
                            <td>${escapeHtml(flightNumbers.get(ticket.flight_id) ?? "—")}</td>
                            <td>${escapeHtml(ticket.seat_no ?? "—")}</td>
                            <td>${status(ticket.status)}</td>
                            <td>${ticket.boarding_pass_code && ["CHECKED_IN", "BOARDED"].includes(ticket.status) ? `
                                <span>${escapeHtml(ticket.boarding_pass_code)}</span>
                                <button class="outline" type="button" data-boarding-pass="${ticket.id}">Скачать PDF</button>
                            ` : "—"}</td>
                        </tr>
                    `))}
                </div>
            `;
            $("#book-ticket").onsubmit = async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const button = form.querySelector("button");
                button.disabled = true;
                try {
                    await formPost(form, "/tickets");
                } catch (error) {
                    toast(error.message);
                } finally {
                    button.disabled = false;
                }
            };
            const onlineCheckin = $("#online-checkin");
            if (onlineCheckin) onlineCheckin.onsubmit = submitCheckin;
            const openProfile = $("#open-passenger-profile");
            if (openProfile) openProfile.onclick = () => showPage("profile");
            content.querySelectorAll("[data-boarding-pass]").forEach((button) => {
                const id = button.dataset.boardingPass;
                button.onclick = () => downloadPdf(button, `/tickets/${id}/boarding-pass/pdf`, `boarding-pass-${id}.pdf`);
            });
        } else if (page === "baggage") {
            const canAcceptBaggage = role === "CHECKIN_AGENT" || role === "DB_ADMIN";
            const [rows, tickets] = await Promise.all([
                api("/baggage"),
                canAcceptBaggage ? api("/tickets") : []
            ]);

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Багаж пассажиров</h3>
                    </div>

                    ${
                        canAcceptBaggage
                            ? `
                                <form
                                    id="baggage-form"
                                    class="toolbar"
                                >
                                    <select name="ticket_id" aria-label="Билет пассажира" required ${tickets.length ? "" : "disabled"}>
                                        <option value="">${tickets.length ? "Выберите билет" : "Нет билетов для приёма багажа"}</option>
                                        ${tickets.map(ticket => `
                                            <option value="${ticket.id}">
                                                ${escapeHtml(ticket.ticket_no)} · ${escapeHtml(ticket.passenger_name || "—")} · ${escapeHtml(ticket.flight_no || "—")}
                                            </option>
                                        `).join("")}
                                    </select>

                                    <input
                                        name="tag_no"
                                        aria-label="Багажная бирка" placeholder="Багажная бирка"
                                        required
                                    >

                                    <input
                                        name="weight_kg"
                                        type="number"
                                        step=".1"
                                        aria-label="Вес, кг" placeholder="Вес, кг"
                                        required
                                    >

                                    <button class="primary" ${tickets.length ? "" : "disabled"}>
                                        Принять багаж
                                    </button>
                                </form>
                            `
                            : ""
                    }

                    ${table(
                        [
                            "ID",
                            "Билет",
                            "Бирка",
                            "Вес, кг",
                            "Статус"
                        ],
                        rows.map((baggage) => `
                            <tr>
                                <td>${baggage.id}</td>
                                <td>${baggage.ticket_id}</td>
                                <td>${escapeHtml(baggage.tag_no)}</td>
                                <td>${baggage.weight_kg}</td>
                                <td>${status(baggage.status)}</td>
                            </tr>
                        `)
                    )}
                </div>
            `;

            if ($("#baggage-form")) {
                $("#baggage-form").onsubmit = submitBaggage;
            }

        // ----------------------------------------------------
        // ДОСМОТР БЕЗОПАСНОСТИ
        // ----------------------------------------------------

        } else if (page === "security") {
            const [rows, passengers, flights] = await Promise.all([
                api("/inspections"),
                api("/passengers"),
                api("/flights")
            ]);

            if (request !== pageRequest) return;

            const passengerNames = new Map(passengers.map(passenger => [passenger.id, passenger.full_name]));
            const flightNames = new Map(flights.map(flight => [
                flight.id,
                `${flight.flight_no} · ${flight.origin} — ${flight.destination}`
            ]));

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Контроль безопасности</h3>
                    </div>

                    <form
                        id="inspection-form"
                        class="toolbar"
                    >
                        <select name="passenger_id" aria-label="Пассажир" required>
                            <option value="">${passengers.length ? "Выберите пассажира" : "Нет пассажиров"}</option>
                            ${passengers.map(passenger => `
                                <option value="${passenger.id}">${escapeHtml(passenger.full_name)} · №${passenger.id}</option>
                            `).join("")}
                        </select>

                        <select name="flight_id" aria-label="Рейс" required>
                            <option value="">${flights.length ? "Выберите рейс" : "Нет рейсов"}</option>
                            ${flights.map(flight => `
                                <option value="${flight.id}">
                                    ${escapeHtml(flight.flight_no)} · ${escapeHtml(flight.origin)} — ${escapeHtml(flight.destination)}
                                    · ${new Date(flight.departure).toLocaleString("ru-RU")}
                                </option>
                            `).join("")}
                        </select>

                        <select name="result" aria-label="Результат досмотра">
                            <option value="PASSED">
                                Досмотр пройден
                            </option>

                            <option value="REJECTED">
                                Отказ
                            </option>

                            <option value="SECONDARY_CHECK">
                                Повторный досмотр
                            </option>
                        </select>

                        <input
                            name="notes"
                            aria-label="Комментарий" placeholder="Комментарий"
                        >

                        <button class="primary">
                            Зафиксировать
                        </button>
                    </form>

                    <div class="toolbar">
                        <input id="inspection-search" type="search" aria-label="Поиск досмотров" placeholder="Поиск по пассажиру или рейсу">
                        <select id="inspection-result-filter" aria-label="Фильтр журнала по результату">
                            <option value="">Все результаты</option>
                            ${["PASSED", "REJECTED", "SECONDARY_CHECK"].map(value => `
                                <option value="${value}">${statusLabel(value)}</option>
                            `).join("")}
                        </select>
                    </div>

                    ${table(
                        [
                            "ID",
                            "Пассажир",
                            "Рейс",
                            "Результат",
                            "Время",
                            "Комментарий",
                            "Действия"
                        ],
                        rows.map((inspection) => `
                            <tr data-inspection-result="${escapeHtml(inspection.result)}">
                                <td>${inspection.id}</td>
                                <td>${escapeHtml(passengerNames.get(inspection.passenger_id) ?? "—")}</td>
                                <td>${escapeHtml(flightNames.get(inspection.flight_id) ?? "—")}</td>
                                <td>${status(inspection.result)}</td>
                                <td>
                                    ${new Date(
                                        inspection.checked_at
                                    ).toLocaleString()}
                                </td>
                                <td>${escapeHtml(inspection.notes?.trim() || "—")}</td>
                                <td>${inspection.can_delete ? `
                                    <button type="button" class="outline" data-delete-inspection="${inspection.id}">
                                        Удалить
                                    </button>
                                ` : "—"}</td>
                            </tr>
                        `)
                    )}
                </div>
            `;

            $("#inspection-form").onsubmit = submitInspection;
            const resultFilter = $("#inspection-result-filter");
            const inspectionSearch = $("#inspection-search");
            const filterInspections = () => {
                const query = inspectionSearch.value.trim().toLowerCase();
                content.querySelectorAll("[data-inspection-result]").forEach(row => {
                    const matchStatus = !resultFilter.value || row.dataset.inspectionResult === resultFilter.value;
                    const matchSearch = `${row.cells[1].textContent} ${row.cells[2].textContent}`.toLowerCase().includes(query);
                    row.hidden = !matchStatus || !matchSearch;
                });
            };
            resultFilter.onchange = filterInspections;
            inspectionSearch.oninput = filterInspections;
            content.querySelectorAll("[data-delete-inspection]").forEach((button) => {
                button.onclick = async () => {
                    const id = button.dataset.deleteInspection;
                    if (!window.confirm(`Удалить запись досмотра №${id}?`)) return;
                    button.disabled = true;
                    try {
                        await api(`/inspections/${id}`, { method: "DELETE" });
                        toast("Запись досмотра удалена");
                        if (button.isConnected) showPage("security");
                    } catch (error) {
                        toast(error.message);
                        button.disabled = false;
                    }
                };
            });

        // ----------------------------------------------------
        // ПРЕТЕНЗИИ ПО БАГАЖУ
        // ----------------------------------------------------

        } else if (page === "claims") {
            const [rows, baggage] = await Promise.all([api("/claims"), api("/baggage")]);

            if (request !== pageRequest) return;

            const baggageLabels = new Map(baggage.map(item => [
                item.id, `Бирка ${item.tag_no} · Билет ${item.ticket_no || "—"}`
            ]));

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Обращения по багажу</h3>
                    </div>

                    <form id="claim-form" class="toolbar">
                        <select name="baggage_id" aria-label="Багаж" required ${baggage.length ? "" : "disabled"}>
                            <option value="">${baggage.length ? "Выберите багаж" : "Нет багажа для претензии"}</option>
                            ${baggage.map(item => `
                                <option value="${item.id}">${escapeHtml(baggageLabels.get(item.id))}</option>
                            `).join("")}
                        </select>

                        <select name="claim_type" aria-label="Тип претензии">
                            <option value="LOST">Потерян</option>
                            <option value="DAMAGED">Повреждён</option>
                            <option value="DELAYED">Задержан</option>
                        </select>

                        <input
                            name="description"
                            aria-label="Описание проблемы" placeholder="Описание проблемы"
                            required
                        >

                        <button class="primary" ${baggage.length ? "" : "disabled"}>
                            Создать претензию
                        </button>
                    </form>

                    ${role === "CHECKIN_AGENT" && rows.length ? `
                        <h3>Обработка претензии</h3>
                        <form id="claim-update" class="toolbar">
                            <select name="claim_id" aria-label="Претензия" required>
                                <option value="">Выберите претензию</option>
                                ${rows.map(claim => `<option value="${claim.id}">
                                    №${claim.id} · ${escapeHtml(statusLabel(claim.type))}
                                </option>`).join("")}
                            </select>
                            <select name="new_status" aria-label="Новый статус претензии">
                                ${["REVIEW", "APPROVED", "REJECTED", "PAID"].map(value =>
                                    `<option value="${value}">${statusLabel(value)}</option>`).join("")}
                            </select>
                            <input name="compensation" type="number" min="0" max="9999999999.99" step="0.01"
                                placeholder="Компенсация" aria-label="Компенсация" required>
                            <button class="primary">Сохранить</button>
                        </form>
                    ` : ""}

                    ${table(
                        [
                            "ID",
                            "Багаж",
                            "Тип",
                            "Описание",
                            "Статус",
                            "Компенсация"
                        ],
                        rows.map((claim) => `
                            <tr>
                                <td>${claim.id}</td>
                                <td>${escapeHtml(baggageLabels.get(claim.baggage_id) ?? `№${claim.baggage_id}`)}</td>
                                <td>${escapeHtml(statusLabel(claim.type))}</td>
                                <td>${escapeHtml(claim.description)}</td>
                                <td>${status(claim.status)}</td>
                                <td>${claim.compensation}</td>
                            </tr>
                        `)
                    )}
                </div>
            `;

            $("#claim-form").onsubmit = submitClaim;
            const claimUpdate = $("#claim-update");
            if (claimUpdate) {
                claimUpdate.elements.claim_id.onchange = () => {
                    const selected = rows.find(claim => String(claim.id) === claimUpdate.elements.claim_id.value);
                    claimUpdate.elements.compensation.value = selected?.compensation ?? "";
                };
                claimUpdate.onsubmit = async (event) => {
                    event.preventDefault();
                    const form = event.currentTarget;
                    const {claim_id, ...params} = Object.fromEntries(new FormData(form));
                    const button = form.querySelector("button");
                    button.disabled = true;
                    try {
                        await api(`/claims/${claim_id}?${new URLSearchParams(params)}`, { method: "PATCH" });
                        toast("Претензия обновлена");
                        if (form.isConnected) showPage("claims");
                    } catch (error) {
                        toast(error.message);
                    } finally {
                        button.disabled = false;
                    }
                };
            }

        // ----------------------------------------------------
        // АНАЛИТИКА
        // ----------------------------------------------------

        } else if (page === "reports") {
            const data = await api("/reports/summary");

            if (request !== pageRequest) return;

            content.innerHTML = `
                <div class="stats">
                    ${stat("Рейсы", data.flights, "Всего в базе")}
                    ${stat("Пассажиры", data.passengers, "Всего в базе")}
                    ${stat("Багаж", data.baggage, "Всего в базе")}
                    ${stat("Претензии", data.claims, "Всего в базе")}
                </div>

                <div class="panel">
                    <div class="panel-head report-head">
                        <div>
                            <h3>Отчёт о работе аэропорта</h3>
                            <p>Общая статистика, распределение по статусам и расписание рейсов.</p>
                        </div>
                        <button class="primary" type="button" id="download-report">Скачать PDF</button>
                    </div>
                </div>
            `;

            $("#download-report").onclick = downloadReport;

        // ----------------------------------------------------
        // АДМИНИСТРИРОВАНИЕ
        // ----------------------------------------------------

        } else if (page === "admin") {
            const [users, audit, passengers] = await Promise.all([
                api("/admin/users"),
                api("/admin/audit"),
                api("/passengers")
            ]);

            if (request !== pageRequest) return;

            const userLogins = new Map(users.map(user => [user.id, user.login]));
            const passengerOptions = passengers.map(passenger => `
                <option value="${passenger.id}">${escapeHtml(passenger.full_name)} · №${passenger.id}</option>
            `).join("");

            content.innerHTML = `
                <div class="panel">
                    <div class="panel-head">
                        <h3>Учётные записи</h3>
                    </div>

                    <form id="user-form" class="toolbar">
                        <input
                            name="login"
                            aria-label="Логин" placeholder="Логин"
                            required
                        >

                        <input
                            name="password"
                            type="password"
                            minlength="8"
                            aria-label="Пароль (от 8 символов)" placeholder="Пароль (от 8 символов)"
                            required
                        >

                        <select name="role" aria-label="Роль пользователя">
                            ${Object.keys(roleNames).map((userRole) => `
                                <option value="${userRole}">
                                    ${roleNames[userRole]}
                                </option>
                            `).join("")}
                        </select>

                        <select name="passenger_id" aria-label="Профиль пассажира" hidden disabled>
                            <option value="">Выберите профиль пассажира</option>
                            ${passengerOptions}
                        </select>

                        <button class="primary">
                            Создать пользователя
                        </button>
                    </form>

                    ${table(
                        ["ID", "Логин", "Роль", "Активен", "Действия"],
                        users.map((user) => `
                            <tr>
                                <td>${user.id}</td>
                                <td>${escapeHtml(user.login)}</td>
                                <td>${roleNames[user.role]}</td>
                                <td>${user.is_active ? "Да" : "Нет"}</td>
                                <td>${user.login === loginName ? "—" : `
                                    <button type="button" class="outline" data-toggle-user="${user.id}">
                                        ${user.is_active ? "Отключить" : "Включить"}
                                    </button>
                                    <button type="button" class="outline" data-delete-user="${user.id}">
                                        Удалить
                                    </button>
                                `}</td>
                            </tr>
                        `)
                    )}
                </div>

                <div class="panel">
                    <h3>Привязка профиля пассажира</h3>
                    <form id="link-passenger-form" class="toolbar">
                        <select name="user_id" aria-label="Учётная запись пассажира" required>
                            <option value="">Выберите логин пассажира</option>
                            ${users.filter(user => user.role === "PASSENGER").map(user => `
                                <option value="${user.id}">${escapeHtml(user.login)}</option>
                            `).join("")}
                        </select>
                        <select name="passenger_id" aria-label="Профиль пассажира" required>
                            <option value="">Выберите профиль пассажира</option>
                            ${passengerOptions}
                        </select>
                        <button class="primary">Привязать профиль</button>
                    </form>
                </div>

                <div class="panel">
                    <div class="panel-head">
                        <div>
                            <h3>Резервное копирование и восстановление</h3>
                            <p>Копия содержит данные базы, в том числе учётные записи и аудит. Храните её в закрытом месте.</p>
                        </div>
                        <button class="primary" type="button" id="backup-download">Скачать копию</button>
                    </div>
                    <form id="backup-restore" class="toolbar">
                        <input type="file" name="archive" accept=".airport-backup" aria-label="Файл резервной копии" required>
                        <button class="outline">Восстановить данные</button>
                    </form>
                    <p class="muted">Восстановление заменит текущие данные выбранной копией и завершит все сеансы.</p>
                </div>

                <div class="panel">
                    <h3>Журнал аудита</h3>

                    ${table(
                        [
                            "Время",
                            "Пользователь",
                            "Действие",
                            "Сущность",
                            "ID записи"
                        ],
                        audit.map((item) => `
                            <tr>
                                <td>
                                    ${new Date(
                                        item.created_at
                                    ).toLocaleString()}
                                </td>
                                <td>${escapeHtml(item.user_id == null
                                    ? "Система"
                                    : userLogins.get(item.user_id) ?? `Пользователь №${item.user_id}`)}</td>
                                <td>${escapeHtml(item.action)}</td>
                                <td>${escapeHtml(item.entity)}</td>
                                <td>${item.record_id ?? "—"}</td>
                            </tr>
                        `)
                    )}
                </div>
            `;

            const userForm = $("#user-form");
            $("#backup-download").onclick = downloadDatabaseBackup;
            $("#backup-restore").onsubmit = restoreDatabaseBackup;
            const roleField = userForm.elements.role;
            const passengerField = userForm.elements.passenger_id;
            roleField.onchange = () => {
                const needsPassenger = roleField.value === "PASSENGER";
                passengerField.hidden = !needsPassenger;
                passengerField.disabled = !needsPassenger;
                passengerField.required = needsPassenger;
            };
            roleField.onchange();
            userForm.onsubmit = submitUser;
            $("#link-passenger-form").onsubmit = async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const {user_id, passenger_id} = Object.fromEntries(new FormData(form));
                const button = form.querySelector("button");
                button.disabled = true;
                try {
                    await api(`/admin/users/${user_id}/passenger?passenger_id=${passenger_id}`, { method: "PATCH" });
                    toast("Профиль пассажира привязан");
                    if (form.isConnected) showPage("admin");
                } catch (error) {
                    toast(error.message);
                } finally {
                    button.disabled = false;
                }
            };
            content.querySelectorAll("[data-toggle-user]").forEach((button) => {
                const target = users.find(user => String(user.id) === button.dataset.toggleUser);
                button.onclick = async () => {
                    button.disabled = true;
                    try {
                        await api(`/admin/users/${target.id}/active?active=${!target.is_active}`, { method: "PATCH" });
                        toast(target.is_active ? "Доступ отключён" : "Доступ включён");
                        if (button.isConnected) showPage("admin");
                    } catch (error) {
                        toast(error.message);
                        button.disabled = false;
                    }
                };
            });
            content.querySelectorAll("[data-delete-user]").forEach((button) => {
                const target = users.find((user) => String(user.id) === button.dataset.deleteUser);
                button.onclick = async () => {
                    if (!window.confirm(`Удалить учётную запись «${target.login}»?`)) return;
                    button.disabled = true;
                    try {
                        await api(`/admin/users/${target.id}`, { method: "DELETE" });
                        toast("Учётная запись удалена");
                        if (button.isConnected) showPage("admin");
                    } catch (error) {
                        toast(error.message);
                        button.disabled = false;
                    }
                };
            });
        }

    } catch (error) {
        if (request !== pageRequest) return;
        content.innerHTML = `
            <div class="panel empty">
                Не удалось загрузить страницу:
                ${escapeHtml(error.message)}

                <br><br>

                <button
                    class="outline"
                    onclick="showPage('${page}')"
                >
                    Повторить
                </button>
            </div>
        `;
    }
}


// ============================================================
// ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ ОТОБРАЖЕНИЯ
// ============================================================

function stat(label, value, description) {
    return `
        <div class="stat">
            <small>${label}</small>
            <strong>${value}</strong>
            <span>${description}</span>
        </div>
    `;
}

function flightTable(rows) {
    return table(
        [
            "Рейс",
            "Направление",
            "Вылет",
            "Прибытие",
            "Статус"
        ],
        rows.map((flight) => `
            <tr>
                <td class="flight-no">
                    ${escapeHtml(flight.flight_no)}
                </td>

                <td>
                    ${escapeHtml(flight.origin)}
                    →
                    ${escapeHtml(flight.destination)}
                </td>

                <td>
                    ${new Date(flight.departure).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}
                </td>

                <td>
                    ${new Date(flight.arrival).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" })}
                </td>

                <td>${status(flight.status)}</td>
            </tr>
        `)
    );
}

function passengerTable(rows) {
    return table(
        [
            "ID",
            "ФИО",
            "Паспорт",
            "E-mail",
            "Телефон"
        ],
        rows.map((passenger) => `
            <tr>
                <td>${passenger.id}</td>
                <td>${escapeHtml(passenger.full_name)}</td>
                <td>${escapeHtml(passenger.passport_no)}</td>
                <td>${escapeHtml(passenger.email || "—")}</td>
                <td>${escapeHtml(passenger.phone || "—")}</td>
            </tr>
        `)
    );
}

function field(label, name, type = "text") {
    return `
        <div class="field">
            <label>
                ${label}
                <input
                    name="${name}"
                    type="${type}"
                    required
                >
            </label>
        </div>
    `;
}


// ============================================================
// ОТПРАВКА ФОРМ
// ============================================================

async function formPost(form, path) {
    const data = Object.fromEntries(new FormData(form));

    for (const key of Object.keys(data)) {
        if (data[key] === "") {
            delete data[key];
        } else if (form.elements[key]?.type === "number") {
            data[key] = Number(data[key]);
        }
    }

    await api(path, {
        method: "POST",
        body: JSON.stringify(data)
    });

    toast("Операция успешно выполнена");

    const activePage =
        document.querySelector("nav a.active")?.dataset.page ||
        "dashboard";

    if (form.isConnected) showPage(activePage);
}


async function submitFlight(event) {
    event.preventDefault();

    const form = event.target;

    if (!form.reportValidity()) {
        return;
    }

    const data = Object.fromEntries(
        new FormData(form)
    );

    [
        "airline_id",
        "aircraft_id",
        "departure_airport_id",
        "arrival_airport_id"
    ].forEach(key => {
        data[key] = Number(data[key]);
    });

    if (
        data.departure_airport_id ===
        data.arrival_airport_id
    ) {
        toast("Аэропорты вылета и прибытия должны различаться");
        return;
    }

    if (
        new Date(data.scheduled_arrival) <=
        new Date(data.scheduled_departure)
    ) {
        toast("Прибытие должно быть позже вылета");
        return;
    }

    [
        "scheduled_departure",
        "scheduled_arrival"
    ].forEach(key => {
        data[key] = new Date(data[key]).toISOString();
    });

    if (form.elements.aircraft_id.disabled) {
        toast("Выберите доступный самолёт");
        return;
    }

    const button = $("#create-flight-button");
    button.disabled = true;
    button.textContent = "Создание...";

    try {
        const result = await api("/flights", {
            method: "POST",
            body: JSON.stringify(data)
        });

        toast(`Рейс ${result.flight_no} успешно создан`);

        if (form.isConnected) showPage("operations");

    } catch (error) {
        toast(error.message);

    } finally {
        button.disabled = false;
        button.textContent = "Создать рейс";
    }
}


async function submitStatus(event) {
    event.preventDefault();

    const data = Object.fromEntries(
        new FormData(event.target)
    );

    try {
        await api(
            `/flights/${data.flight_id}/status?new_status=${data.new_status}`,
            { method: "PATCH" }
        );

        toast("Статус обновлён");

    } catch (error) {
        toast(error.message);
    }
}

async function submitPassenger(event) {
    event.preventDefault();

    try {
        await formPost(event.target, "/passengers");

    } catch (error) {
        toast(error.message);
    }
}

async function submitCheckin(event) {
    event.preventDefault();

    const form = event.target;
    const data = Object.fromEntries(new FormData(form));

    data.ticket_id = Number(data.ticket_id);

    try {
        const result = await api("/check-in", {
            method: "POST",
            body: JSON.stringify(data)
        });

        toast(
            "Посадочный талон: " +
            result.boarding_pass_code
        );

        if (form.isConnected) showPage(role === "PASSENGER" ? "tickets" : "checkin");

    } catch (error) {
        toast(error.message);
    }
}

async function submitBaggage(event) {
    event.preventDefault();

    try {
        await formPost(event.target, "/baggage");

    } catch (error) {
        toast(error.message);
    }
}

async function submitInspection(event) {
    event.preventDefault();

    const data = Object.fromEntries(
        new FormData(event.target)
    );

    data.passenger_id = Number(data.passenger_id);
    data.flight_id = Number(data.flight_id);

    try {
        await formPost(event.target, "/inspections");

    } catch (error) {
        toast(error.message);
    }
}

async function submitClaim(event) {
    event.preventDefault();

    try {
        await formPost(event.target, "/claims");

    } catch (error) {
        toast(error.message);
    }
}

async function submitUser(event) {
    event.preventDefault();

    try {
        await formPost(event.target, "/admin/users");

    } catch (error) {
        toast(error.message);
    }
}

async function downloadDatabaseBackup(event) {
    const button = event.currentTarget;
    button.disabled = true;
    try {
        const archive = await api("/admin/database/backup", { method: "POST" }, "backup");
        const url = URL.createObjectURL(archive);
        const link = document.createElement("a");
        link.href = url;
        link.download = `airport-${new Date().toISOString().replaceAll(":", "-")}.airport-backup`;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 30_000);
        toast("Резервная копия скачана");
    } catch (error) {
        toast(error.message);
    } finally {
        button.disabled = false;
    }
}

async function restoreDatabaseBackup(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = form.elements.archive.files[0];
    if (!file) return;
    if (file.size > 12 * 1024 * 1024) {
        toast("Размер копии превышает 12 МБ");
        return;
    }
    if (!window.confirm(`Восстановить базу из файла «${file.name}»? Изменения после создания копии будут потеряны. Все пользователи должны будут войти снова.`)) return;
    const button = form.querySelector("button");
    button.disabled = true;
    try {
        await api("/admin/database/restore", {
            method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file
        });
        clearSession();
        toast("База восстановлена. Войдите снова");
    } catch (error) {
        toast(error.message);
    } finally {
        button.disabled = false;
    }
}
function downloadReport(event) {
    return downloadPdf(event.currentTarget, "/reports/pdf", "airport_report.pdf");
}

async function downloadPdf(button, path, filename) {
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Формируем PDF…";

    try {
        const pdf = await api(path, {}, "blob");
        const url = URL.createObjectURL(pdf);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch (error) {
        toast(error.message);
    } finally {
        button.disabled = false;
        button.textContent = label;
    }
}


// ============================================================
// ОБРАБОТЧИКИ АВТОРИЗАЦИИ И НАВИГАЦИИ
// ============================================================

$("#login-form").onsubmit = async (event) => {
    event.preventDefault();

    const data = Object.fromEntries(
        new FormData(event.target)
    );

    try {
        const session = await api("/auth/login", {
            method: "POST",
            body: JSON.stringify(data)
        });

        setSession(session);
        toast("Вход выполнен");

    } catch (error) {
        toast(error.message);
    }
};

$("#logout").onclick = clearSession;

$("#nav").onclick = (event) => {
    const link = event.target.closest("[data-page]");

    if (link && !link.hidden) {
        event.preventDefault();
        showPage(link.dataset.page);
    }
};


// ============================================================
// ИНИЦИАЛИЗАЦИЯ ПРИ ЗАПУСКЕ
// ============================================================

$("#clock").textContent = new Date().toLocaleDateString(
    "ru-RU",
    {
        day: "2-digit",
        month: "long",
        year: "numeric"
    }
);

refreshShell();
if (token) {
    // Проверяем сохранённый вход даже на страницах с публичными данными.
    api("/auth/me").catch(() => {
        // API уже обрабатывает 401. При сетевой ошибке пользователь может повторить запрос.
    });
}
