CREATE TABLE IF NOT EXISTS users (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 full_name VARCHAR(120) NOT NULL,
 email VARCHAR(190) NOT NULL UNIQUE,
 password_hash VARCHAR(255) NOT NULL,
 account_type ENUM('trainee','coach','dual','organization') NOT NULL,
 active_mode ENUM('trainee','coach','play','organization') NOT NULL,
 phone VARCHAR(30),
 bio TEXT,
 avatar_url TEXT,
 location_label VARCHAR(255),
 latitude DECIMAL(10,7), longitude DECIMAL(10,7),
 organization_name VARCHAR(160),
 theme ENUM('light','dark') NOT NULL DEFAULT 'light',
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 INDEX idx_users_type(account_type), INDEX idx_users_location(latitude,longitude)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS activity_subcategories (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 category ENUM('Dance','Esports','Sports & Games','Combat Training') NOT NULL,
 name VARCHAR(100) NOT NULL,
 created_by BIGINT UNSIGNED NULL,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 UNIQUE KEY uq_activity_subcategory(category,name),
 FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS coach_profiles (
 user_id BIGINT UNSIGNED PRIMARY KEY,
 headline VARCHAR(180), experience_years SMALLINT DEFAULT 0,
 hourly_rate DECIMAL(10,2) NOT NULL DEFAULT 0,
 activities JSON NOT NULL,
 categories JSON NOT NULL,
 verification_status ENUM('unverified','pending','verified') DEFAULT 'unverified',
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS coach_availability (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 coach_id BIGINT UNSIGNED NOT NULL,
 weekday TINYINT UNSIGNED NOT NULL,
 start_time TIME NOT NULL,
 end_time TIME NOT NULL,
 active BOOLEAN DEFAULT TRUE,
 FOREIGN KEY(coach_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX idx_availability(coach_id,weekday,active)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS venues (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 organization_id BIGINT UNSIGNED NOT NULL,
 name VARCHAR(180) NOT NULL,
 category ENUM('Dance','Esports','Sports & Games','Combat Training') NOT NULL,
 subcategory VARCHAR(100) NOT NULL,
 activity VARCHAR(100) NOT NULL,
 description TEXT,
 address VARCHAR(255) NOT NULL,
 latitude DECIMAL(10,7) NOT NULL,
 longitude DECIMAL(10,7) NOT NULL,
 outdoor BOOLEAN DEFAULT FALSE,
 max_capacity SMALLINT UNSIGNED NOT NULL DEFAULT 1,
 opening_time TIME NOT NULL DEFAULT '09:00:00',
 closing_time TIME NOT NULL DEFAULT '21:00:00',
 operating_days JSON NULL,
 slot_minutes SMALLINT UNSIGNED DEFAULT 60,
 slot_price DECIMAL(10,2) NOT NULL,
 images JSON,
 is_active BOOLEAN DEFAULT TRUE,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(organization_id) REFERENCES users(id),
 INDEX idx_venues_geo(latitude,longitude), INDEX idx_venues_category(category)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 booking_code VARCHAR(32) NOT NULL UNIQUE,
 booking_type ENUM('coaching','venue') NOT NULL,
 trainee_id BIGINT UNSIGNED NOT NULL,
 coach_id BIGINT UNSIGNED NULL,
 venue_id BIGINT UNSIGNED NULL,
 organization_id BIGINT UNSIGNED NULL,
 activity VARCHAR(100) NOT NULL,
 start_at DATETIME NOT NULL,
 end_at DATETIME NOT NULL,
 status ENUM('pending','accepted','declined','reschedule_pending','cancelled','completed') DEFAULT 'pending',
 amount DECIMAL(10,2) NOT NULL,
 party_size SMALLINT UNSIGNED NOT NULL DEFAULT 1,
 reservation_expires_at DATETIME NULL,
 coach_share DECIMAL(10,2) DEFAULT 0,
 organization_share DECIMAL(10,2) DEFAULT 0,
 notes TEXT,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 FOREIGN KEY(trainee_id) REFERENCES users(id),
 FOREIGN KEY(coach_id) REFERENCES users(id),
 FOREIGN KEY(venue_id) REFERENCES venues(id),
 FOREIGN KEY(organization_id) REFERENCES users(id),
 INDEX idx_booking_coach_time(coach_id,start_at,end_at,status),
 INDEX idx_booking_venue_time(venue_id,start_at,end_at,status),
 INDEX idx_booking_trainee(trainee_id,start_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS reschedule_requests (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 booking_id BIGINT UNSIGNED NOT NULL,
 requested_by BIGINT UNSIGNED NOT NULL,
 proposed_start DATETIME NOT NULL,
 proposed_end DATETIME NOT NULL,
 note TEXT,
 original_status ENUM('pending','accepted') NOT NULL DEFAULT 'accepted',
 status ENUM('pending','accepted','declined') DEFAULT 'pending',
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
 FOREIGN KEY(requested_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payments (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 booking_id BIGINT UNSIGNED NOT NULL,
 payer_id BIGINT UNSIGNED NOT NULL,
 provider ENUM('razorpay','stripe','manual','demo_qr') DEFAULT 'razorpay',
 provider_order_id VARCHAR(190), provider_payment_id VARCHAR(190),
 amount DECIMAL(10,2) NOT NULL,
 coach_credit DECIMAL(10,2) DEFAULT 0,
 organization_credit DECIMAL(10,2) DEFAULT 0,
 status ENUM('created','authorized','captured','failed','refunded','cancelled') DEFAULT 'created',
 payment_method VARCHAR(60), failure_reason VARCHAR(500),
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(booking_id) REFERENCES bookings(id), FOREIGN KEY(payer_id) REFERENCES users(id),
 UNIQUE KEY uq_provider_payment(provider_payment_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS demo_payment_sessions (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 token_hash CHAR(64) NOT NULL UNIQUE,
 payment_id BIGINT UNSIGNED NOT NULL UNIQUE,
 booking_id BIGINT UNSIGNED NOT NULL,
 payer_id BIGINT UNSIGNED NOT NULL,
 amount DECIMAL(10,2) NOT NULL,
 status ENUM('pending','paid','cancelled','expired') NOT NULL DEFAULT 'pending',
 expires_at DATETIME NOT NULL,
 created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 CONSTRAINT fk_demo_session_payment FOREIGN KEY(payment_id) REFERENCES payments(id) ON DELETE CASCADE,
 CONSTRAINT fk_demo_session_booking FOREIGN KEY(booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
 CONSTRAINT fk_demo_session_payer FOREIGN KEY(payer_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX idx_demo_session_booking(booking_id,status), INDEX idx_demo_session_expiry(status,expires_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS organization_ledger (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 organization_id BIGINT UNSIGNED NOT NULL,
 booking_id BIGINT UNSIGNED,
 payment_id BIGINT UNSIGNED,
 entry_type ENUM('credit','debit') NOT NULL,
 amount DECIMAL(10,2) NOT NULL,
 memo VARCHAR(255),
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(organization_id) REFERENCES users(id),
 FOREIGN KEY(booking_id) REFERENCES bookings(id), FOREIGN KEY(payment_id) REFERENCES payments(id),
 INDEX idx_ledger_org(organization_id,created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS coach_ledger (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 coach_id BIGINT UNSIGNED NOT NULL,
 booking_id BIGINT UNSIGNED NOT NULL,
 payment_id BIGINT UNSIGNED NOT NULL,
 entry_type ENUM('credit','debit') NOT NULL,
 amount DECIMAL(10,2) NOT NULL,
 memo VARCHAR(255),
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(coach_id) REFERENCES users(id), FOREIGN KEY(booking_id) REFERENCES bookings(id), FOREIGN KEY(payment_id) REFERENCES payments(id),
 UNIQUE KEY uq_coach_payment(coach_id,payment_id), INDEX idx_coach_ledger(coach_id,created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 user_id BIGINT UNSIGNED NOT NULL,
 title VARCHAR(180) NOT NULL,
 body TEXT NOT NULL,
 kind VARCHAR(50) DEFAULT 'general',
 read_at DATETIME NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX idx_notifications_user(user_id,read_at,created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS conversations (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 user_one BIGINT UNSIGNED NOT NULL,
 user_two BIGINT UNSIGNED NOT NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 UNIQUE KEY uq_conversation(user_one,user_two),
 FOREIGN KEY(user_one) REFERENCES users(id), FOREIGN KEY(user_two) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS messages (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 conversation_id BIGINT UNSIGNED NOT NULL,
 sender_id BIGINT UNSIGNED NOT NULL,
 body TEXT NOT NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
 FOREIGN KEY(sender_id) REFERENCES users(id), INDEX idx_messages_conversation(conversation_id,created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS esports_profiles (
 user_id BIGINT UNSIGNED PRIMARY KEY,
 player_tag VARCHAR(40) NOT NULL UNIQUE,
 gamer_tag VARCHAR(80),
 public_opt_in BOOLEAN NOT NULL DEFAULT TRUE,
 game VARCHAR(100),
 rating INT DEFAULT 1000,
 wins INT DEFAULT 0,
 losses INT DEFAULT 0,
 FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS esports_challenges (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 challenger_id BIGINT UNSIGNED NOT NULL,
 opponent_id BIGINT UNSIGNED NOT NULL,
 game VARCHAR(100) NOT NULL,
 match_format VARCHAR(20) NOT NULL DEFAULT '1v1',
 match_type VARCHAR(20) NOT NULL DEFAULT 'casual',
 scheduled_at DATETIME,
 challenge_note VARCHAR(500),
 status ENUM('pending','accepted','declined','reported','confirmed','disputed') DEFAULT 'pending',
 winner_id BIGINT UNSIGNED,
 result_reported_by BIGINT UNSIGNED,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(challenger_id) REFERENCES users(id), FOREIGN KEY(opponent_id) REFERENCES users(id),
 FOREIGN KEY(winner_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS friend_requests (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 requester_id BIGINT UNSIGNED NOT NULL,
 requested_id BIGINT UNSIGNED NOT NULL,
 status ENUM('pending','accepted','declined','cancelled') NOT NULL DEFAULT 'pending',
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
 UNIQUE KEY uq_friend_request_pair(requester_id,requested_id),
 FOREIGN KEY(requester_id) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(requested_id) REFERENCES users(id) ON DELETE CASCADE,
 INDEX idx_friend_request_inbox(requested_id,status,created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS friendships (
 user_one BIGINT UNSIGNED NOT NULL,
 user_two BIGINT UNSIGNED NOT NULL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(user_one,user_two),
 FOREIGN KEY(user_one) REFERENCES users(id) ON DELETE CASCADE,
 FOREIGN KEY(user_two) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS activity_events (
 id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
 host_id BIGINT UNSIGNED NOT NULL,
 title VARCHAR(180) NOT NULL,
 category ENUM('Dance','Esports','Sports & Games','Combat Training') NOT NULL,
 description TEXT,
 starts_at DATETIME NOT NULL,
 venue_id BIGINT UNSIGNED,
 capacity INT,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(host_id) REFERENCES users(id), FOREIGN KEY(venue_id) REFERENCES venues(id)
) ENGINE=InnoDB;


-- Reference taxonomy only (not demo users, venues, bookings or payment data).
INSERT INTO activity_subcategories(category,name,created_by,is_active) VALUES
('Dance','Hip-Hop',NULL,1),('Dance','Contemporary',NULL,1),('Dance','Bollywood',NULL,1),('Dance','Classical',NULL,1),('Dance','Zumba',NULL,1),('Dance','Ballet',NULL,1),('Dance','Salsa',NULL,1),
('Esports','Valorant',NULL,1),('Esports','BGMI',NULL,1),('Esports','Counter-Strike 2',NULL,1),('Esports','Dota 2',NULL,1),('Esports','EA SPORTS FC',NULL,1),
('Sports & Games','Football',NULL,1),('Sports & Games','Badminton',NULL,1),('Sports & Games','Basketball',NULL,1),('Sports & Games','Tennis',NULL,1),('Sports & Games','Swimming',NULL,1),('Sports & Games','Cricket',NULL,1),('Sports & Games','Volleyball',NULL,1),
('Combat Training','Boxing',NULL,1),('Combat Training','Karate',NULL,1),('Combat Training','Taekwondo',NULL,1),('Combat Training','Kickboxing',NULL,1),('Combat Training','MMA',NULL,1)
ON DUPLICATE KEY UPDATE is_active=1;
