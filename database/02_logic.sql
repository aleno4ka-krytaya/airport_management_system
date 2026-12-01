CREATE OR REPLACE FUNCTION prevent_invalid_flight_time() RETURNS trigger AS $$
BEGIN
 IF NEW.scheduled_arrival <= NEW.scheduled_departure THEN
   RAISE EXCEPTION 'Arrival must be later than departure';
 END IF;
 RETURN NEW;
END; $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_flight_time ON flights;
CREATE TRIGGER trg_flight_time BEFORE INSERT OR UPDATE ON flights
FOR EACH ROW EXECUTE FUNCTION prevent_invalid_flight_time();

CREATE OR REPLACE PROCEDURE set_flight_status(p_flight_id BIGINT, p_status VARCHAR)
LANGUAGE plpgsql AS $$
BEGIN
 UPDATE flights SET status = p_status WHERE id = p_flight_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'Flight not found'; END IF;
END; $$;

CREATE OR REPLACE PROCEDURE check_in_ticket(p_ticket_id BIGINT, p_seat VARCHAR)
LANGUAGE plpgsql AS $$
BEGIN
 UPDATE tickets SET seat_no = p_seat, booking_status = 'CHECKED_IN'
 WHERE id = p_ticket_id AND booking_status = 'BOOKED';
 IF NOT FOUND THEN RAISE EXCEPTION 'Ticket unavailable'; END IF;
END; $$;

CREATE OR REPLACE VIEW v_flight_load AS
SELECT f.id, f.flight_no, f.status, a.seat_capacity,
       COUNT(t.id) FILTER (WHERE t.booking_status <> 'CANCELLED') AS booked_seats,
       ROUND(100.0 * COUNT(t.id) FILTER (WHERE t.booking_status <> 'CANCELLED') / NULLIF(a.seat_capacity,0), 2) AS load_percent
FROM flights f JOIN aircraft a ON a.id=f.aircraft_id
LEFT JOIN tickets t ON t.flight_id=f.id GROUP BY f.id,a.seat_capacity;
