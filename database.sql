CREATE DATABASE IF NOT EXISTS medclinic_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE medclinic_db;
SET NAMES utf8mb4;
SET @previous_time_zone = @@session.time_zone;
SET time_zone = '+05:00';

-- Үлгі деректер тек кестелер алғаш құрылғанда енгізіледі.
SET @seed = NOT EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = DATABASE() AND table_name = 'patients'
);

CREATE TABLE IF NOT EXISTS users (
    id INT PRIMARY KEY AUTO_INCREMENT,
    username VARCHAR(50) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS patients (
    id INT PRIMARY KEY AUTO_INCREMENT,
    full_name VARCHAR(100) NOT NULL,
    iin CHAR(12) UNIQUE NOT NULL,
    birth_date DATE NOT NULL,
    gender VARCHAR(10) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    address VARCHAR(200),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE IF NOT EXISTS patient_accounts (
    patient_id INT PRIMARY KEY,
    email VARCHAR(254) CHARACTER SET ascii COLLATE ascii_general_ci UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    CONSTRAINT fk_account_patient FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS doctors (
    id INT PRIMARY KEY AUTO_INCREMENT,
    full_name VARCHAR(100) NOT NULL,
    specialty VARCHAR(100) NOT NULL,
    room VARCHAR(10) NOT NULL,
    phone VARCHAR(20),
    experience INT,
    education VARCHAR(255)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE doctors ADD COLUMN IF NOT EXISTS education VARCHAR(255);

CREATE TABLE IF NOT EXISTS appointments (
    id INT PRIMARY KEY AUTO_INCREMENT,
    patient_id INT NOT NULL,
    doctor_id INT NOT NULL,
    appointment_date DATE NOT NULL,
    appointment_time TIME NOT NULL,
    reason VARCHAR(255),
    status VARCHAR(30) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_appointment_patient FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE RESTRICT,
    CONSTRAINT fk_appointment_doctor FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE RESTRICT,
    CONSTRAINT uq_doctor_slot UNIQUE (doctor_id, appointment_date, appointment_time),
    CONSTRAINT chk_appointment_status CHECK (status IN ('Жазылды', 'Қабылданды')),
    INDEX idx_appointment_date (appointment_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS patient_log (
    id INT PRIMARY KEY AUTO_INCREMENT,
    patient_id INT,
    patient_name VARCHAR(100),
    action VARCHAR(50),
    action_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_log_patient (patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE OR REPLACE VIEW appointment_details AS
SELECT a.id, a.patient_id, a.doctor_id, p.full_name AS patient_name,
       d.full_name AS doctor_name, d.specialty, d.room,
       a.appointment_date, a.appointment_time, a.reason, a.status
FROM appointments AS a
INNER JOIN patients AS p ON p.id = a.patient_id
INNER JOIN doctors AS d ON d.id = a.doctor_id;

DELIMITER //
CREATE PROCEDURE IF NOT EXISTS AddPatient(
    IN p_name VARCHAR(100), IN p_iin CHAR(12), IN p_birth DATE,
    IN p_gender VARCHAR(10), IN p_phone VARCHAR(20), IN p_address VARCHAR(200)
)
BEGIN
    INSERT INTO patients (full_name, iin, birth_date, gender, phone, address)
    VALUES (p_name, p_iin, p_birth, p_gender, p_phone, p_address);
END//

CREATE PROCEDURE IF NOT EXISTS GetPatientAppointments(IN p_patient_id INT)
BEGIN
    SELECT * FROM appointment_details
    WHERE patient_id = p_patient_id
      AND (status = 'Қабылданды' OR TIMESTAMP(appointment_date, appointment_time) <= NOW())
    ORDER BY appointment_date DESC, appointment_time DESC;
END//

CREATE TRIGGER IF NOT EXISTS after_patient_insert AFTER INSERT ON patients
FOR EACH ROW
BEGIN
    INSERT INTO patient_log (patient_id, patient_name, action)
    VALUES (NEW.id, NEW.full_name, 'Қосылды');
END//

CREATE TRIGGER IF NOT EXISTS after_patient_update AFTER UPDATE ON patients
FOR EACH ROW
BEGIN
    INSERT INTO patient_log (patient_id, patient_name, action)
    VALUES (NEW.id, NEW.full_name, 'Өңделді');
END//

CREATE TRIGGER IF NOT EXISTS after_patient_delete AFTER DELETE ON patients
FOR EACH ROW
BEGIN
    INSERT INTO patient_log (patient_id, patient_name, action)
    VALUES (OLD.id, OLD.full_name, 'Жойылды');
END//
DELIMITER ;

START TRANSACTION;

INSERT INTO patients (id, full_name, iin, birth_date, gender, phone, address)
SELECT 1, 'Аян Төлегенов', '000000000001', '1991-05-01', 'Ер', '+70000000001', 'Үлгі көшесі, 1' WHERE @seed
UNION ALL
SELECT 2, 'Айша Нұрланқызы', '000000000002', '1992-05-02', 'Әйел', '+70000000002', 'Үлгі көшесі, 2' WHERE @seed
UNION ALL
SELECT 3, 'Данияр Сәрсенов', '000000000003', '1993-05-03', 'Ер', '+70000000003', 'Үлгі көшесі, 3' WHERE @seed
UNION ALL
SELECT 4, 'Меруерт Есенова', '000000000004', '1994-05-04', 'Әйел', '+70000000004', 'Үлгі көшесі, 4' WHERE @seed
UNION ALL
SELECT 5, 'Ержан Қасымов', '000000000005', '1995-05-05', 'Ер', '+70000000005', 'Үлгі көшесі, 5' WHERE @seed
UNION ALL
SELECT 6, 'Дана Сейітова', '000000000006', '1996-05-06', 'Әйел', '+70000000006', 'Үлгі көшесі, 6' WHERE @seed
UNION ALL
SELECT 7, 'Нұрбек Мұратов', '000000000007', '1997-05-07', 'Ер', '+70000000007', 'Үлгі көшесі, 7' WHERE @seed
UNION ALL
SELECT 8, 'Аружан Ермекова', '000000000008', '1998-05-08', 'Әйел', '+70000000008', 'Үлгі көшесі, 8' WHERE @seed
UNION ALL
SELECT 9, 'Бауыржан Жолдасов', '000000000009', '1999-05-09', 'Ер', '+70000000009', 'Үлгі көшесі, 9' WHERE @seed
UNION ALL
SELECT 10, 'Әсел Кәрімова', '000000000010', '1990-05-10', 'Әйел', '+70000000010', 'Үлгі көшесі, 10' WHERE @seed
UNION ALL
SELECT 11, 'Арман Дүйсенов', '000000000011', '1991-05-11', 'Ер', '+70000000011', 'Үлгі көшесі, 11' WHERE @seed
UNION ALL
SELECT 12, 'Мадина Омарова', '000000000012', '1992-05-12', 'Әйел', '+70000000012', 'Үлгі көшесі, 12' WHERE @seed
UNION ALL
SELECT 13, 'Самат Әбілов', '000000000013', '1993-05-13', 'Ер', '+70000000013', 'Үлгі көшесі, 13' WHERE @seed
UNION ALL
SELECT 14, 'Жанар Ахметова', '000000000014', '1994-05-14', 'Әйел', '+70000000014', 'Үлгі көшесі, 14' WHERE @seed
UNION ALL
SELECT 15, 'Әлихан Оразов', '000000000015', '1995-05-15', 'Ер', '+70000000015', 'Үлгі көшесі, 15' WHERE @seed
UNION ALL
SELECT 16, 'Іңкәр Қанатова', '000000000016', '1996-05-16', 'Әйел', '+70000000016', 'Үлгі көшесі, 16' WHERE @seed
UNION ALL
SELECT 17, 'Бекзат Ниязов', '000000000017', '1997-05-17', 'Ер', '+70000000017', 'Үлгі көшесі, 17' WHERE @seed
UNION ALL
SELECT 18, 'Айсұлу Тілеубаева', '000000000018', '1998-05-18', 'Әйел', '+70000000018', 'Үлгі көшесі, 18' WHERE @seed
UNION ALL
SELECT 19, 'Мирас Әлімжанов', '000000000019', '1999-05-19', 'Ер', '+70000000019', 'Үлгі көшесі, 19' WHERE @seed
UNION ALL
SELECT 20, 'Салтанат Тұрарқызы', '000000000020', '1990-05-20', 'Әйел', '+70000000020', 'Үлгі көшесі, 20' WHERE @seed;

INSERT INTO doctors (id, full_name, specialty, room, phone, experience)
SELECT 1, 'Сәуле Аманова', 'Терапевт', '101', '+70000000101', 5 WHERE @seed
UNION ALL
SELECT 2, 'Ермек Бекенов', 'Кардиолог', '102', '+70000000102', 6 WHERE @seed
UNION ALL
SELECT 3, 'Гүлнар Әділова', 'Невропатолог', '103', '+70000000103', 7 WHERE @seed
UNION ALL
SELECT 4, 'Марат Қайратов', 'Стоматолог', '104', '+70000000104', 8 WHERE @seed
UNION ALL
SELECT 5, 'Талғат Нұрпейісов', 'Хирург', '105', '+70000000105', 9 WHERE @seed
UNION ALL
SELECT 6, 'Айгүл Сабирова', 'Педиатр', '106', '+70000000106', 10 WHERE @seed
UNION ALL
SELECT 7, 'Назерке Ақылова', 'Офтальмолог', '107', '+70000000107', 11 WHERE @seed
UNION ALL
SELECT 8, 'Әділ Жұмабеков', 'Дерматолог', '108', '+70000000108', 12 WHERE @seed;

INSERT INTO appointments (patient_id, doctor_id, appointment_date, appointment_time, reason, status)
SELECT 1, 1, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '09:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 2, 2, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '10:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 3, 3, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '11:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 4, 4, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '09:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 5, 5, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '10:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 6, 6, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '11:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 7, 7, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '09:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 8, 8, DATE_ADD(CURRENT_DATE, INTERVAL -2 DAY), '10:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 9, 1, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '11:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 10, 2, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '09:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 11, 3, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '10:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 12, 4, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '11:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 13, 5, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '09:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 14, 6, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '10:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 15, 7, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '11:00:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 16, 8, DATE_ADD(CURRENT_DATE, INTERVAL -1 DAY), '09:30:00', 'Жоспарлы тексеру', 'Қабылданды' WHERE @seed
UNION ALL
SELECT 17, 1, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '10:00:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 18, 2, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '11:30:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 19, 3, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '09:00:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 20, 4, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '10:30:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 1, 5, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '11:00:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 2, 6, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '09:30:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 3, 7, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '10:00:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 4, 8, DATE_ADD(CURRENT_DATE, INTERVAL 0 DAY), '11:30:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed
UNION ALL
SELECT 5, 1, DATE_ADD(CURRENT_DATE, INTERVAL 1 DAY), '09:00:00', 'Жоспарлы тексеру', 'Жазылды' WHERE @seed;


-- Қосымша үлгі дәрігерлер бұрын орнатылған қорға да енгізіледі.
CREATE TEMPORARY TABLE demo_doctor_roster ENGINE=InnoDB AS
SELECT roster.*, CONCAT('+70000000', roster.room) AS phone
FROM (
    SELECT 'Айдана Сейдахметова' AS full_name, 'Терапевт' AS specialty, '109' AS room, 7 AS experience
    UNION ALL
    SELECT 'Нұржан Әбдірахманов', 'Кардиолог', '110', 11
    UNION ALL
    SELECT 'Ләззат Қожахметова', 'Невропатолог', '111', 9
    UNION ALL
    SELECT 'Асқар Дәулетов', 'Стоматолог', '112', 6
    UNION ALL
    SELECT 'Бақытжан Сапаров', 'Хирург', '113', 16
    UNION ALL
    SELECT 'Жанель Оспанова', 'Педиатр', '114', 5
    UNION ALL
    SELECT 'Айбек Тұрсынов', 'Офтальмолог', '115', 8
    UNION ALL
    SELECT 'Гүлмира Қасенова', 'Дерматолог', '116', 12
    UNION ALL
    SELECT 'Айнұр Мейрамова', 'Терапевт', '117', 10
    UNION ALL
    SELECT 'Қайрат Омаров', 'Кардиолог', '118', 15
    UNION ALL
    SELECT 'Салима Елеусізова', 'Невропатолог', '119', 13
    UNION ALL
    SELECT 'Дәурен Қабылов', 'Стоматолог', '120', 7
    UNION ALL
    SELECT 'Рауан Есенов', 'Хирург', '121', 14
    UNION ALL
    SELECT 'Мөлдір Бекеева', 'Педиатр', '122', 8
    UNION ALL
    SELECT 'Әсел Сұлтанова', 'Офтальмолог', '123', 6
    UNION ALL
    SELECT 'Марат Қалиұлы', 'Дерматолог', '124', 10
    UNION ALL
    SELECT 'Шынар Ибраева', 'Терапевт', '125', 9
) AS roster;

INSERT INTO doctors (full_name, specialty, room, phone, experience)
SELECT roster.full_name, roster.specialty, roster.room, roster.phone, roster.experience
FROM demo_doctor_roster AS roster
WHERE NOT EXISTS (
    SELECT 1 FROM doctors WHERE doctors.full_name = roster.full_name
);

UPDATE doctors
JOIN demo_doctor_roster AS roster ON roster.full_name = doctors.full_name AND roster.room = doctors.room
SET doctors.phone = roster.phone
WHERE doctors.phone IS NULL OR doctors.phone = '';

DROP TEMPORARY TABLE demo_doctor_roster;

-- Лендингтегі ойдан шығарылған дәрігерлердің білім деректері.
UPDATE doctors AS d
JOIN (
    SELECT 'Бақытжан Сапаров' AS full_name, '113' AS room,
           'Қарағанды медицина университеті · жалпы хирургия' AS education
    UNION ALL SELECT 'Қайрат Омаров', '118', 'Астана медицина университеті · кардиология'
    UNION ALL SELECT 'Рауан Есенов', '121', 'С. Д. Асфендияров атындағы Қазақ ұлттық медицина университеті · жалпы хирургия'
    UNION ALL SELECT 'Салима Елеусізова', '119', 'Семей медицина университеті · неврология'
    UNION ALL SELECT 'Әділ Жұмабеков', '108', 'Астана медицина университеті · дерматовенерология'
    UNION ALL SELECT 'Гүлмира Қасенова', '116', 'Қарағанды медицина университеті · дерматовенерология'
) AS demo ON demo.full_name = d.full_name AND demo.room = d.room
SET d.education = demo.education
WHERE d.education IS NULL;

-- phpMyAdmin арқылы тікелей импорттауға арналған оқу аккаунты.
INSERT INTO users (username, password, full_name)
SELECT 'admin', 'pbkdf2:sha256:600000$KN3Rox6QRIvLg46E$47d02496218fc627361a3b6efa146bf6343d96fe6bbfac079940cac44163da10', 'Клиника тіркеушісі'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = 'admin');

COMMIT;
SET time_zone = @previous_time_zone;
