-- PostgreSQL production schema for Aarogyam Healthcare Navigator & Cost Platform
-- Run with: psql "$DATABASE_URL" -f migrations/001_postgres_schema.sql

CREATE TABLE IF NOT EXISTS hospitals (
    hospital_id TEXT PRIMARY KEY,
    hospital_name TEXT NOT NULL,
    category TEXT NOT NULL,
    ownership_type TEXT,
    official_website TEXT,
    source_url TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hospital_locations (
    location_id SERIAL PRIMARY KEY,
    hospital_id TEXT NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    address TEXT NOT NULL,
    locality TEXT,
    city TEXT NOT NULL,
    district TEXT NOT NULL,
    division TEXT,
    state TEXT NOT NULL DEFAULT 'Madhya Pradesh',
    pin_code CHAR(6),
    latitude DOUBLE PRECISION CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION CHECK (longitude BETWEEN -180 AND 180),
    coordinate_status TEXT,
    map_search_url TEXT
);

CREATE TABLE IF NOT EXISTS hospital_departments (
    department_id SERIAL PRIMARY KEY,
    hospital_id TEXT NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    department_name TEXT NOT NULL,
    specialty TEXT NOT NULL,
    UNIQUE (hospital_id, department_name)
);

CREATE TABLE IF NOT EXISTS hospital_services (
    service_id SERIAL PRIMARY KEY,
    hospital_id TEXT NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    service_key TEXT NOT NULL,
    service_name TEXT NOT NULL,
    service_category TEXT NOT NULL,
    opd_available BOOLEAN,
    ipd_available BOOLEAN,
    emergency_available BOOLEAN,
    icu_available BOOLEAN
);

CREATE TABLE IF NOT EXISTS doctors (
    doctor_id TEXT PRIMARY KEY,
    hospital_id TEXT NOT NULL REFERENCES hospitals(hospital_id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    specialty TEXT NOT NULL,
    qualification TEXT,
    source_url TEXT,
    last_verified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS diagnostic_centres (
    centre_id TEXT PRIMARY KEY,
    centre_name TEXT NOT NULL,
    city TEXT NOT NULL,
    district TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'Madhya Pradesh',
    address TEXT,
    radiology_available BOOLEAN,
    pathology_available BOOLEAN,
    source_url TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
);

CREATE TABLE IF NOT EXISTS medical_procedures (
    procedure_id TEXT PRIMARY KEY,
    service_key TEXT NOT NULL,
    procedure_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit TEXT NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS room_categories (
    room_category_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS source_documents (
    source_document_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    organization TEXT NOT NULL,
    category TEXT NOT NULL,
    source_url TEXT NOT NULL,
    sha256_hash CHAR(64) NOT NULL UNIQUE,
    license_status TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    publication_date DATE,
    downloaded_at TIMESTAMPTZ,
    quality_score NUMERIC(5,2),
    validation_status TEXT NOT NULL CHECK (validation_status IN ('approved', 'quarantine', 'rejected')),
    storage_uri TEXT
);

CREATE TABLE IF NOT EXISTS document_extractions (
    extraction_id SERIAL PRIMARY KEY,
    source_document_id TEXT NOT NULL REFERENCES source_documents(source_document_id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    extraction_method TEXT NOT NULL,
    extracted_text TEXT,
    ocr_confidence NUMERIC(5,2),
    entities_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS hospital_pricing (
    pricing_id SERIAL PRIMARY KEY,
    hospital_id TEXT REFERENCES hospitals(hospital_id) ON DELETE SET NULL,
    procedure_id TEXT NOT NULL REFERENCES medical_procedures(procedure_id) ON DELETE RESTRICT,
    price_min NUMERIC(12,2) CHECK (price_min >= 0),
    price_max NUMERIC(12,2) CHECK (price_max >= 0),
    currency CHAR(3) NOT NULL DEFAULT 'INR',
    pricing_unit TEXT NOT NULL,
    room_category TEXT REFERENCES room_categories(room_category_id),
    price_type TEXT NOT NULL CHECK (price_type IN ('published', 'estimated', 'unverified', 'unavailable', 'reference_only')),
    use_scope TEXT NOT NULL,
    district TEXT,
    effective_date DATE,
    source_document_id TEXT REFERENCES source_documents(source_document_id),
    source_page INTEGER,
    verification_status TEXT NOT NULL DEFAULT 'unverified',
    last_verified_at TIMESTAMPTZ,
    CHECK (price_min IS NULL OR price_max IS NULL OR price_min <= price_max)
);

CREATE TABLE IF NOT EXISTS healthcare_schemes (
    scheme_id TEXT PRIMARY KEY,
    family TEXT NOT NULL,
    scheme_name TEXT NOT NULL,
    scope_type TEXT NOT NULL CHECK (scope_type IN ('national', 'state')),
    state_code TEXT,
    eligibility_summary TEXT,
    coverage_summary TEXT,
    exclusions JSONB,
    discover_rules JSONB,
    verification_url TEXT NOT NULL,
    source_document_id TEXT REFERENCES source_documents(source_document_id),
    last_verified_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_locations_district ON hospital_locations(district);
CREATE INDEX IF NOT EXISTS idx_pricing_hospital ON hospital_pricing(hospital_id);
CREATE INDEX IF NOT EXISTS idx_pricing_procedure ON hospital_pricing(procedure_id);
CREATE INDEX IF NOT EXISTS idx_pricing_district ON hospital_pricing(district);
CREATE INDEX IF NOT EXISTS idx_docs_category ON source_documents(category);
