# Data model

The existing SQLite facility, doctor, price, scheme, card and metadata tables remain unchanged. The price payload links hospital_id, procedure_id and service_key to a district, location, cost interval or fixed tariff, use_scope, source_url, source_date, checked_on and verification_status. Synthetic dates are fixture metadata and carry no assurance of verification. Confidence is synthetic or unrated.

Public seed contains six facilities, one synthetic doctor, 21 prices and one scheme. Specialty and service lists derive from the catalog. No schema migration was needed. Do not add patient tables to this startup-rebuilt file. Plans remain in browser memory. There are no persistent patient accounts, profiles, documents, chat histories or patient audit tables.
