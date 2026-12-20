"""Create the single-club booking schema."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""
        CREATE TABLE courts (
            id SERIAL NOT NULL,
            name VARCHAR(80) NOT NULL,
            active BOOLEAN NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (name)
        )
    """)
    op.execute("""
        CREATE TABLE users (
            id SERIAL NOT NULL,
            email VARCHAR(254) NOT NULL,
            name VARCHAR(100) NOT NULL,
            hashed_password VARCHAR NOT NULL,
            is_active BOOLEAN NOT NULL,
            is_admin BOOLEAN NOT NULL,
            token_version INTEGER NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_email ON users (lower(email))
    """)
    op.execute("""
        CREATE TABLE bookings (
            id SERIAL NOT NULL,
            court_id INTEGER NOT NULL,
            owner_id INTEGER NOT NULL,
            start TIMESTAMP WITH TIME ZONE NOT NULL,
            end_time TIMESTAMP WITH TIME ZONE NOT NULL,
            mode VARCHAR NOT NULL,
            cancelled BOOLEAN NOT NULL,
            PRIMARY KEY (id),
            CHECK (mode IN ('solo', 'einzel', 'doppel')),
            CHECK (start < end_time),
            CONSTRAINT no_overlap_confirmed EXCLUDE USING gist (court_id WITH =, tstzrange(start, end_time, '[)') WITH &&) WHERE (NOT cancelled),
            FOREIGN KEY(court_id) REFERENCES courts (id),
            FOREIGN KEY(owner_id) REFERENCES users (id)
        )
    """)
    op.execute("""
        CREATE INDEX ix_bookings_owner_id ON bookings (owner_id)
    """)
    op.execute("""
        CREATE TABLE participants (
            booking_id INTEGER NOT NULL,
            position INTEGER NOT NULL,
            user_id INTEGER,
            PRIMARY KEY (booking_id, position),
            CHECK (position BETWEEN 1 AND 4),
            CHECK (position <> 1 OR user_id IS NOT NULL),
            UNIQUE (booking_id, user_id),
            FOREIGN KEY(booking_id) REFERENCES bookings (id),
            FOREIGN KEY(user_id) REFERENCES users (id)
        )
    """)
    op.execute("""
        CREATE INDEX ix_participants_user_id ON participants (user_id)
    """)


def downgrade():
    op.drop_table("participants")
    op.drop_table("bookings")
    op.drop_table("users")
    op.drop_table("courts")
