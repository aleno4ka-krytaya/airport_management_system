INSERT INTO airports(iata_code,name,city,timezone) VALUES
('SVO','Шереметьево','Москва','Europe/Moscow'),('LED','Пулково','Санкт-Петербург','Europe/Moscow')
ON CONFLICT DO NOTHING;
INSERT INTO airlines(iata_code,name) VALUES ('SU','Аэрофлот'),('DP','Победа') ON CONFLICT DO NOTHING;
