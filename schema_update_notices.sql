-- Add posted_by column to notices
ALTER TABLE notices ADD COLUMN posted_by TEXT DEFAULT 'warden';