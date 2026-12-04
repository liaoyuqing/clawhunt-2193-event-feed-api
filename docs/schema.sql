-- DDL for the mini event feed, exported from a live PostgreSQL 16 server.
-- Applied revision: alembic head, executed against a scratch schema before reading
-- the catalog back; nothing here is compiled from SQLAlchemy metadata.
-- Server: PostgreSQL 16.16
-- Captured: 2026-12-04T15:24:20Z
-- Method: alembic upgrade head, then pg_attribute / pg_constraint / pg_index.
-- Timestamps are stored without a time zone, as naive UTC.

CREATE TABLE events (
	id uuid NOT NULL,
	org_id uuid NOT NULL,
	site_id uuid NOT NULL,
	title character varying(200) NOT NULL,
	cover_url character varying(500) NOT NULL,
	cover_w integer NOT NULL,
	cover_h integer NOT NULL,
	start_at timestamp without time zone NOT NULL,
	end_at timestamp without time zone NOT NULL,
	signup_start_at timestamp without time zone NOT NULL,
	signup_end_at timestamp without time zone NOT NULL,
	venue_name character varying(100) NOT NULL,
	event_type character varying(20) NOT NULL,
	access_level character varying(20) NOT NULL,
	capacity integer NOT NULL,
	confirmed_count integer NOT NULL,
	waitlist_count integer NOT NULL,
	recap_status character varying(20) NOT NULL,
	status character varying(20) NOT NULL,
	published_at timestamp without time zone NOT NULL,
	organizer_name character varying(100) NOT NULL,
	organizer_phone character varying(32) NOT NULL,
	organizer_email character varying(120) NOT NULL,
	organizer_wechat character varying(64) NOT NULL,
	created_at timestamp without time zone NOT NULL,
	created_by character varying(64) NOT NULL,
	updated_at timestamp without time zone NOT NULL,
	deleted_at timestamp without time zone,
	notes text,
	CONSTRAINT events_pkey PRIMARY KEY (id)
);

CREATE INDEX ix_events_end_at ON events USING btree (end_at);
CREATE INDEX ix_events_signup_end_at ON events USING btree (signup_end_at);
CREATE INDEX ix_events_site_id ON events USING btree (site_id);
CREATE INDEX ix_events_start_at ON events USING btree (start_at);
