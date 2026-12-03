CREATE TABLE appliance_models (
    code text PRIMARY KEY,
    display_name text NOT NULL,
    serial_floor integer NOT NULL CHECK (serial_floor > 0),
    serial_ceiling integer NOT NULL CHECK (serial_ceiling >= serial_floor)
);

CREATE TABLE service_bulletins (
    code text PRIMARY KEY,
    model_code text NOT NULL REFERENCES appliance_models,
    required boolean NOT NULL DEFAULT true
);

CREATE TABLE bulletin_revisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bulletin_code text NOT NULL REFERENCES service_bulletins,
    revision integer NOT NULL CHECK (revision > 0),
    serial_from integer NOT NULL CHECK (serial_from > 0),
    serial_through integer NOT NULL CHECK (serial_through >= serial_from),
    title text NOT NULL CHECK (length(btrim(title)) BETWEEN 1 AND 100),
    body text NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 4000),
    source_file text NOT NULL,
    supersedes_id bigint,
    UNIQUE (bulletin_code, revision),
    UNIQUE (bulletin_code, id),
    FOREIGN KEY (bulletin_code, supersedes_id) REFERENCES bulletin_revisions (bulletin_code, id)
);
