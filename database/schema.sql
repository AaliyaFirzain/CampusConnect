
-- CampusConnect Test Database Schema
-- Target DBMS: TiDB Cloud (MySQL compatible)

CREATE DATABASE IF NOT EXISTS campusconnect_test
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE campusconnect_test;

-- 1. Users
CREATE TABLE IF NOT EXISTS Users (
    user_id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'student', 'organizer') NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_users PRIMARY KEY (user_id),
    CONSTRAINT uq_users_email UNIQUE (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Students
CREATE TABLE IF NOT EXISTS Students (
    user_id INT NOT NULL,
    department VARCHAR(50) NOT NULL,
    year TINYINT NOT NULL,
    phone VARCHAR(15) NULL,
    roll_number VARCHAR(20) NOT NULL,
    CONSTRAINT pk_students PRIMARY KEY (user_id),
    CONSTRAINT uq_students_roll_number UNIQUE (roll_number),
    CONSTRAINT chk_students_year CHECK (year BETWEEN 1 AND 4),
    CONSTRAINT fk_students_user FOREIGN KEY (user_id)
        REFERENCES Users (user_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Clubs
CREATE TABLE IF NOT EXISTS Clubs (
    club_id INT NOT NULL AUTO_INCREMENT,
    club_name VARCHAR(100) NOT NULL,
    description TEXT NULL,
    faculty_incharge VARCHAR(100) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_clubs PRIMARY KEY (club_id),
    CONSTRAINT uq_clubs_club_name UNIQUE (club_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Events
CREATE TABLE IF NOT EXISTS Events (
    event_id INT NOT NULL AUTO_INCREMENT,
    title VARCHAR(150) NOT NULL,
    description TEXT NULL,
    event_date DATETIME NOT NULL,
    venue VARCHAR(100) NOT NULL,
    max_participants INT NOT NULL,
    club_id INT NULL,
    organizer_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT pk_events PRIMARY KEY (event_id),
    CONSTRAINT chk_events_max_participants CHECK (max_participants > 0),
    CONSTRAINT fk_events_club FOREIGN KEY (club_id)
        REFERENCES Clubs (club_id)
        ON DELETE SET NULL
        ON UPDATE CASCADE,
    CONSTRAINT fk_events_organizer FOREIGN KEY (organizer_id)
        REFERENCES Users (user_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Registrations
CREATE TABLE IF NOT EXISTS Registrations (
    registration_id INT NOT NULL AUTO_INCREMENT,
    student_id INT NOT NULL,
    event_id INT NOT NULL,
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status ENUM('Pending', 'Confirmed', 'Cancelled') NOT NULL DEFAULT 'Confirmed',
    CONSTRAINT pk_registrations PRIMARY KEY (registration_id),
    CONSTRAINT uq_registrations_student_event UNIQUE (student_id, event_id),
    CONSTRAINT fk_registrations_student FOREIGN KEY (student_id)
        REFERENCES Students (user_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT fk_registrations_event FOREIGN KEY (event_id)
        REFERENCES Events (event_id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Club_Members
CREATE TABLE IF NOT EXISTS Club_Members (
    student_id INT NOT NULL,
    club_id INT NOT NULL,
    join_date DATE DEFAULT (CURRENT_DATE),
    role ENUM('Member', 'Coordinator') DEFAULT 'Member',
    CONSTRAINT pk_club_members PRIMARY KEY (student_id, club_id),
    CONSTRAINT fk_club_members_student FOREIGN KEY (student_id)
        REFERENCES Students (user_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_club_members_club FOREIGN KEY (club_id)
        REFERENCES Clubs (club_id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
