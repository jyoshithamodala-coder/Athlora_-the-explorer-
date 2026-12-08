-- Athlora feature expansion migration for databases created from the earlier schema.
-- Run once against the existing `athlora` database using MySQL Workbench.
-- This migration preserves existing users, venues, bookings and ledger records.

DELIMITER $$
DROP PROCEDURE IF EXISTS athlora_migrate_002$$
CREATE PROCEDURE athlora_migrate_002()
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='users' AND column_name='theme') THEN
    ALTER TABLE users ADD COLUMN theme ENUM('light','dark') NOT NULL DEFAULT 'light';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='venues' AND column_name='subcategory') THEN
    ALTER TABLE venues ADD COLUMN subcategory VARCHAR(100) NULL AFTER category;
    UPDATE venues SET subcategory=activity WHERE subcategory IS NULL;
    ALTER TABLE venues MODIFY subcategory VARCHAR(100) NOT NULL;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='venues' AND column_name='max_capacity') THEN
    ALTER TABLE venues ADD COLUMN max_capacity SMALLINT UNSIGNED NOT NULL DEFAULT 1;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='venues' AND column_name='opening_time') THEN
    ALTER TABLE venues ADD COLUMN opening_time TIME NOT NULL DEFAULT '09:00:00';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='venues' AND column_name='closing_time') THEN
    ALTER TABLE venues ADD COLUMN closing_time TIME NOT NULL DEFAULT '21:00:00';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='venues' AND column_name='operating_days') THEN
    ALTER TABLE venues ADD COLUMN operating_days JSON NULL;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='bookings' AND column_name='party_size') THEN
    ALTER TABLE bookings ADD COLUMN party_size SMALLINT UNSIGNED NOT NULL DEFAULT 1;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='bookings' AND column_name='reservation_expires_at') THEN
    ALTER TABLE bookings ADD COLUMN reservation_expires_at DATETIME NULL;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='esports_profiles' AND column_name='player_tag') THEN
    ALTER TABLE esports_profiles ADD COLUMN player_tag VARCHAR(40) NULL AFTER user_id;
    UPDATE esports_profiles SET player_tag=CONCAT('PLAYER#',user_id) WHERE player_tag IS NULL;
    ALTER TABLE esports_profiles MODIFY player_tag VARCHAR(40) NOT NULL;
    ALTER TABLE esports_profiles ADD UNIQUE KEY uq_esports_player_tag(player_tag);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='esports_profiles' AND column_name='public_opt_in') THEN
    ALTER TABLE esports_profiles ADD COLUMN public_opt_in BOOLEAN NOT NULL DEFAULT TRUE;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='esports_challenges' AND column_name='match_format') THEN
    ALTER TABLE esports_challenges ADD COLUMN match_format VARCHAR(20) NOT NULL DEFAULT '1v1';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='esports_challenges' AND column_name='match_type') THEN
    ALTER TABLE esports_challenges ADD COLUMN match_type VARCHAR(20) NOT NULL DEFAULT 'casual';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='esports_challenges' AND column_name='challenge_note') THEN
    ALTER TABLE esports_challenges ADD COLUMN challenge_note VARCHAR(500) NULL;
  END IF;
END$$
CALL athlora_migrate_002()$$
DROP PROCEDURE athlora_migrate_002$$
DELIMITER ;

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

INSERT INTO activity_subcategories(category,name,created_by,is_active) VALUES
('Dance','Hip-Hop',NULL,1),('Dance','Contemporary',NULL,1),('Dance','Bollywood',NULL,1),('Dance','Classical',NULL,1),('Dance','Zumba',NULL,1),('Dance','Ballet',NULL,1),('Dance','Salsa',NULL,1),
('Esports','Valorant',NULL,1),('Esports','BGMI',NULL,1),('Esports','Counter-Strike 2',NULL,1),('Esports','Dota 2',NULL,1),('Esports','EA SPORTS FC',NULL,1),
('Sports & Games','Football',NULL,1),('Sports & Games','Badminton',NULL,1),('Sports & Games','Basketball',NULL,1),('Sports & Games','Tennis',NULL,1),('Sports & Games','Swimming',NULL,1),('Sports & Games','Cricket',NULL,1),('Sports & Games','Volleyball',NULL,1),
('Combat Training','Boxing',NULL,1),('Combat Training','Karate',NULL,1),('Combat Training','Taekwondo',NULL,1),('Combat Training','Kickboxing',NULL,1),('Combat Training','MMA',NULL,1)
ON DUPLICATE KEY UPDATE is_active=1;
