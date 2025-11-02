ALTER TABLE complaints 
ADD COLUMN room_no TEXT,
ADD COLUMN category TEXT,
ADD COLUMN priority TEXT DEFAULT 'Normal',
ADD COLUMN assigned_to TEXT,
ADD COLUMN estimated_completion TEXT,
ADD COLUMN resolution_notes TEXT;