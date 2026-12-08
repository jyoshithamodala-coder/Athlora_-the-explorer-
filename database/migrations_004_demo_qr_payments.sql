-- Athlora demo QR payments. Run once after migrations_002.sql and migrations_003.sql.
-- Simulation only: no UPI or bank transfer is initiated.
USE athlora;
ALTER TABLE payments MODIFY COLUMN provider ENUM('razorpay','stripe','manual','demo_qr') DEFAULT 'razorpay';
ALTER TABLE payments MODIFY COLUMN status ENUM('created','authorized','captured','failed','refunded','cancelled') DEFAULT 'created';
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
SELECT 'Athlora demo QR payment migration 004 completed.' AS result;
