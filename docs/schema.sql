-- DDL for the mini event feed, compiled from the SQLAlchemy 2 metadata
-- Target: PostgreSQL 16. Timestamps are stored as naive UTC.

CREATE TABLE events (
	id UUID NOT NULL, 
	org_id UUID NOT NULL, 
	site_id UUID NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	cover_url VARCHAR(500) NOT NULL, 
	cover_w INTEGER NOT NULL, 
	cover_h INTEGER NOT NULL, 
	start_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	end_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	signup_start_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	signup_end_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	venue_name VARCHAR(100) NOT NULL, 
	event_type VARCHAR(20) NOT NULL, 
	access_level VARCHAR(20) NOT NULL, 
	capacity INTEGER NOT NULL, 
	confirmed_count INTEGER NOT NULL, 
	waitlist_count INTEGER NOT NULL, 
	recap_status VARCHAR(20) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	published_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	organizer_name VARCHAR(100) NOT NULL, 
	organizer_phone VARCHAR(32) NOT NULL, 
	organizer_email VARCHAR(120) NOT NULL, 
	organizer_wechat VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	created_by VARCHAR(64) NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	deleted_at TIMESTAMP WITHOUT TIME ZONE, 
	notes TEXT, 
	PRIMARY KEY (id)
);
CREATE INDEX ix_events_end_at ON events (end_at);
CREATE INDEX ix_events_signup_end_at ON events (signup_end_at);
CREATE INDEX ix_events_site_id ON events (site_id);
CREATE INDEX ix_events_start_at ON events (start_at);
