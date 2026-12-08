-- Payment status metadata for transaction history. Run once after migrations_002.sql.
DELIMITER $$
DROP PROCEDURE IF EXISTS athlora_migrate_003$$
CREATE PROCEDURE athlora_migrate_003()
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='payments' AND column_name='payment_method') THEN
    ALTER TABLE payments ADD COLUMN payment_method VARCHAR(60) NULL;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='payments' AND column_name='failure_reason') THEN
    ALTER TABLE payments ADD COLUMN failure_reason VARCHAR(500) NULL;
  END IF;
END$$
CALL athlora_migrate_003()$$
DROP PROCEDURE athlora_migrate_003$$
DELIMITER ;
