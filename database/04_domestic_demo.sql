BEGIN;
SET LOCAL TIME ZONE 'Europe/Moscow';
SELECT pg_advisory_xact_lock(28460104);

INSERT INTO airports (iata_code, name, city, timezone) VALUES
    ('SVO', 'Шереметьево', 'Москва', 'Europe/Moscow'),
    ('LED', 'Пулково', 'Санкт-Петербург', 'Europe/Moscow'),
    ('KZN', 'Казань', 'Казань', 'Europe/Moscow'),
    ('AER', 'Сочи', 'Сочи', 'Europe/Moscow'),
    ('SVX', 'Кольцово', 'Екатеринбург', 'Asia/Yekaterinburg'),
    ('OVB', 'Толмачёво', 'Новосибирск', 'Asia/Novosibirsk'),
    ('KJA', 'Красноярск', 'Красноярск', 'Asia/Krasnoyarsk')
ON CONFLICT (iata_code) DO NOTHING;

INSERT INTO airlines (iata_code, name)
VALUES ('SU', 'Аэрофлот'), ('DP', 'Победа')
ON CONFLICT (iata_code) DO NOTHING;

INSERT INTO aircraft (airline_id, registration_no, model, seat_capacity, max_takeoff_mass_kg)
SELECT airline.id, demo.registration_no, demo.model, demo.capacity, demo.mass
FROM (VALUES
    ('SU', 'DEMO-SU-01', 'Airbus A320', 158, 78000),
    ('SU', 'DEMO-SU-02', 'Airbus A321', 183, 93500),
    ('DP', 'DEMO-DP-01', 'Boeing 737-800', 189, 79015),
    ('DP', 'DEMO-DP-02', 'Boeing 737-800', 189, 79015)
) AS demo(code, registration_no, model, capacity, mass)
JOIN airlines AS airline ON airline.iata_code = demo.code
ON CONFLICT (registration_no) DO NOTHING;

WITH routes (flight_no, aircraft_no, origin_code, destination_code, departure_offset, duration, status) AS (
    VALUES
        ('SU9901', 'DEMO-SU-01', 'SVO', 'LED', interval '7 hours 20 minutes', interval '1 hour 30 minutes', 'CHECKIN_OPEN'),
        ('SU9902', 'DEMO-SU-02', 'SVO', 'KZN', interval '9 hours 10 minutes', interval '1 hour 35 minutes', 'PLANNED'),
        ('DP9903', 'DEMO-DP-01', 'SVO', 'AER', interval '11 hours 45 minutes', interval '3 hours 35 minutes', 'DELAYED'),
        ('DP9904', 'DEMO-DP-02', 'LED', 'SVX', interval '14 hours 30 minutes', interval '2 hours 55 minutes', 'PLANNED'),
        ('SU9905', 'DEMO-SU-01', 'SVO', 'OVB', interval '1 day 8 hours 50 minutes', interval '4 hours 10 minutes', 'PLANNED'),
        ('SU9906', 'DEMO-SU-02', 'OVB', 'KJA', interval '1 day 16 hours 15 minutes', interval '1 hour 25 minutes', 'PLANNED')
)
INSERT INTO flights (
    airline_id, aircraft_id, departure_airport_id, arrival_airport_id,
    flight_no, origin, destination, scheduled_departure, scheduled_arrival, status
)
SELECT aircraft.airline_id, aircraft.id, origin.id, destination.id,
       routes.flight_no, origin.city, destination.city,
       current_date::timestamptz + departure_offset,
       current_date::timestamptz + departure_offset + duration, routes.status
FROM routes
JOIN aircraft ON aircraft.registration_no = routes.aircraft_no
JOIN airports AS origin ON origin.iata_code = routes.origin_code
JOIN airports AS destination ON destination.iata_code = routes.destination_code
WHERE NOT EXISTS (
    SELECT 1 FROM flights
    WHERE flights.flight_no = routes.flight_no AND flights.aircraft_id = aircraft.id
)
ON CONFLICT (airline_id, flight_no, scheduled_departure) DO NOTHING;

CREATE TEMP TABLE domestic_demo_bookings (
    number integer PRIMARY KEY,
    full_name text NOT NULL,
    flight_no text NOT NULL,
    weight_kg numeric NOT NULL
) ON COMMIT DROP;

INSERT INTO domestic_demo_bookings VALUES
    (1, 'Алексей Воронов', 'SU9901', 17.4),
    (2, 'Мария Соколова', 'SU9901', 21.2),
    (3, 'Илья Миронов', 'SU9902', 13.8),
    (4, 'Анна Белова', 'SU9902', 16.5),
    (5, 'Дмитрий Волков', 'DP9903', 10.1),
    (6, 'Софья Лебедева', 'DP9903', 18.6),
    (7, 'Артём Кузнецов', 'DP9904', 15.0),
    (8, 'Елена Орлова', 'DP9904', 11.7),
    (9, 'Никита Павлов', 'SU9905', 22.4),
    (10, 'Виктория Фролова', 'SU9905', 19.3),
    (11, 'Павел Крылов', 'SU9906', 14.2),
    (12, 'Дарья Морозова', 'SU9906', 20.1);

INSERT INTO passengers (full_name, passport_no)
SELECT full_name, 'RU-DEMO-P-' || number
FROM domestic_demo_bookings
ON CONFLICT (passport_no) DO NOTHING;

INSERT INTO tickets (passenger_id, flight_id, ticket_no, travel_class)
SELECT passenger.id, flight.id, 'RU-DEMO-T-' || demo.number, 'ECONOMY'
FROM domestic_demo_bookings AS demo
JOIN passengers AS passenger ON passenger.passport_no = 'RU-DEMO-P-' || demo.number
JOIN LATERAL (
    SELECT flights.id
    FROM flights
    JOIN aircraft ON aircraft.id = flights.aircraft_id
    WHERE flights.flight_no = demo.flight_no AND aircraft.registration_no LIKE 'DEMO-%'
    ORDER BY flights.id
    LIMIT 1
) AS flight ON true
ON CONFLICT (ticket_no) DO NOTHING;

INSERT INTO baggage (ticket_id, tag_no, weight_kg)
SELECT ticket.id, 'RU-DEMO-B-' || demo.number, demo.weight_kg
FROM domestic_demo_bookings AS demo
JOIN tickets AS ticket ON ticket.ticket_no = 'RU-DEMO-T-' || demo.number
ON CONFLICT (tag_no) DO NOTHING;

SELECT
    count(DISTINCT ticket.flight_id) AS flights,
    count(DISTINCT ticket.passenger_id) AS passengers,
    count(DISTINCT ticket.id) AS tickets,
    count(DISTINCT baggage.id) AS baggage
FROM domestic_demo_bookings AS demo
JOIN tickets AS ticket ON ticket.ticket_no = 'RU-DEMO-T-' || demo.number
JOIN baggage ON baggage.ticket_id = ticket.id AND baggage.tag_no = 'RU-DEMO-B-' || demo.number;

COMMIT;
