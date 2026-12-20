-- 001: initial schema. Reports come in from the API; the worker groups them into incidents.

CREATE TABLE incidents (
    id             bigserial PRIMARY KEY,
    area           text        NOT NULL,
    utility        text        NOT NULL CHECK (utility IN ('power', 'water')),
    status         text        NOT NULL DEFAULT 'pending'
                               CHECK (status IN ('pending', 'confirmed', 'closed')),
    started_at     timestamptz NOT NULL,
    last_report_at timestamptz NOT NULL,
    report_count   integer     NOT NULL DEFAULT 0,
    restored_count integer     NOT NULL DEFAULT 0,
    confirmed_at   timestamptz,
    closed_at      timestamptz,
    close_reason   text CHECK (close_reason IN ('restored', 'stale', 'expired'))
);
-- The worker's hot query: "is there an open incident for this area and utility?"
CREATE INDEX incidents_open_idx ON incidents (area, utility) WHERE status <> 'closed';

CREATE TABLE reports (
    id          bigserial PRIMARY KEY,
    area        text        NOT NULL,
    utility     text        NOT NULL CHECK (utility IN ('power', 'water')),
    note        text        CHECK (char_length(note) <= 140),
    device      text        NOT NULL,  -- salted hash, never the raw device id or IP
    created_at  timestamptz NOT NULL DEFAULT now(),
    incident_id bigint      REFERENCES incidents (id),
    hidden      boolean     NOT NULL DEFAULT false
);
-- Reports the worker has not grouped yet (the safety-net sweep reads this).
CREATE INDEX reports_unprocessed_idx ON reports (created_at) WHERE incident_id IS NULL AND NOT hidden;
CREATE INDEX reports_incident_idx ON reports (incident_id);

-- One "It's back" vote per device per incident.
CREATE TABLE restorations (
    incident_id bigint      NOT NULL REFERENCES incidents (id),
    device      text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (incident_id, device)
);
