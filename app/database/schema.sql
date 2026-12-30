
PRAGMA foreign_keys = ON;

-- =====================================
-- 1. CUSTOMERS
-- =====================================

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone_number TEXT NOT NULL UNIQUE,
    display_name TEXT,
    wa_chat_id TEXT,

    first_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        length(phone_number) BETWEEN 8 AND 20
        AND phone_number NOT GLOB '*[^0-9]*'
    )
);


-- =====================================
-- 2. SESSIONS
-- =====================================

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER NOT NULL,

    status TEXT NOT NULL DEFAULT 'active',
    current_intent TEXT,
    flow_state TEXT,
    context_json TEXT,

    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_activity_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at DATETIME NOT NULL,
    ended_at DATETIME,

    FOREIGN KEY (customer_id)
        REFERENCES customers(id)
        ON DELETE CASCADE,

    CHECK (status IN ('active', 'expired'))
);


-- Satu pelanggan hanya boleh memiliki satu sesi aktif.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_session
ON sessions(customer_id)
WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_sessions_expiry
ON sessions(expires_at);


-- =====================================
-- 3. ADMIN TICKETS
-- =====================================

CREATE TABLE IF NOT EXISTS admin_tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_code TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL,
    originating_session_id INTEGER,

    status TEXT NOT NULL DEFAULT 'waiting_admin',
    assigned_admin_phone TEXT,
    summary TEXT,

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_customer_message_at DATETIME,
    last_admin_reply_at DATETIME,
    closed_at DATETIME,

    FOREIGN KEY (customer_id)
        REFERENCES customers(id)
        ON DELETE CASCADE,

    FOREIGN KEY (originating_session_id)
        REFERENCES sessions(id)
        ON DELETE SET NULL,

    CHECK (
        status IN (
            'waiting_admin',
            'in_progress',
            'closed'
        )
    )
);


-- Satu pelanggan hanya boleh memiliki satu tiket aktif.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_ticket
ON admin_tickets(customer_id)
WHERE status IN ('waiting_admin', 'in_progress');

CREATE INDEX IF NOT EXISTS idx_ticket_customer
ON admin_tickets(customer_id);


-- =====================================
-- 4. MESSAGES
-- =====================================

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id INTEGER,
    session_id INTEGER,
    ticket_id INTEGER,

    provider_message_id TEXT,
    provider_inbox_id TEXT,

    direction TEXT NOT NULL,
    sender_type TEXT NOT NULL,
    sender_phone TEXT,
    recipient_phone TEXT,

    message_type TEXT NOT NULL DEFAULT 'text',
    content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'received',

    provider_timestamp DATETIME,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sent_at DATETIME,
    error_detail TEXT,

    FOREIGN KEY (customer_id)
        REFERENCES customers(id)
        ON DELETE CASCADE,

    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE SET NULL,

    FOREIGN KEY (ticket_id)
        REFERENCES admin_tickets(id)
        ON DELETE SET NULL,

    CHECK (
        direction IN ('inbound', 'outbound', 'internal')
    ),

    CHECK (
        sender_type IN ('customer', 'admin', 'bot', 'system')
    ),

    CHECK (
        message_type IN (
            'text',
            'command',
            'notification',
            'other'
        )
    ),

    CHECK (
        status IN (
            'received',
            'processing',
            'processed',
            'pending',
            'sent',
            'failed',
            'ignored'
        )
    )
);


CREATE INDEX IF NOT EXISTS idx_messages_customer_created
ON messages(customer_id, created_at);

CREATE INDEX IF NOT EXISTS idx_messages_session
ON messages(session_id);

CREATE INDEX IF NOT EXISTS idx_messages_ticket
ON messages(ticket_id);


-- =====================================
-- 5. PROCESSED MESSAGES
-- =====================================

CREATE TABLE IF NOT EXISTS processed_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider_event_id TEXT,
    event_fingerprint TEXT NOT NULL UNIQUE,
    message_id INTEGER,

    processing_status TEXT NOT NULL DEFAULT 'received',
    received_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    processed_at DATETIME,
    error_message TEXT,

    FOREIGN KEY (message_id)
        REFERENCES messages(id)
        ON DELETE SET NULL,

    CHECK (
        processing_status IN (
            'received',
            'processed',
            'failed',
            'ignored'
        )
    )
);


CREATE UNIQUE INDEX IF NOT EXISTS idx_provider_event_id
ON processed_messages(provider_event_id)
WHERE provider_event_id IS NOT NULL;

-- Satu pesan maksimal memiliki satu catatan pemrosesan.
CREATE UNIQUE INDEX IF NOT EXISTS idx_processed_message_id
ON processed_messages(message_id)
WHERE message_id IS NOT NULL;


-- =====================================
-- 6. PRODUCTS (KATALOG DAGING HARIAN)
-- =====================================

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'daging',
    price_per_kg INTEGER NOT NULL,
    min_order_kg REAL NOT NULL DEFAULT 0.5,
    stock_status TEXT NOT NULL DEFAULT 'available',
    cooking_notes TEXT,
    b2b_note TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT,

    CHECK (price_per_kg >= 0),
    CHECK (min_order_kg > 0),
    CHECK (stock_status IN ('available', 'low', 'out_of_stock')),
    CHECK (is_active IN (0, 1))
);


-- =====================================
-- 7. ORDERS (ORDER DRAFT ECERAN / B2B)
-- =====================================

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code TEXT NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL,
    session_id INTEGER,
    ticket_id INTEGER,

    buyer_type TEXT NOT NULL DEFAULT 'retail',
    items_text TEXT NOT NULL,
    items_json TEXT,
    cut_notes TEXT,
    fulfillment_method TEXT NOT NULL,
    delivery_address TEXT,
    schedule_type TEXT NOT NULL,
    schedule_note TEXT,
    estimated_total INTEGER,
    final_subtotal INTEGER,
    shipping_fee INTEGER NOT NULL DEFAULT 0,
    final_total INTEGER,
    payment_status TEXT NOT NULL DEFAULT 'unpaid',
    status TEXT NOT NULL DEFAULT 'waiting_confirmation',

    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    confirmed_at DATETIME,
    paid_at DATETIME,
    closed_at DATETIME,

    FOREIGN KEY (customer_id)
        REFERENCES customers(id)
        ON DELETE CASCADE,

    FOREIGN KEY (session_id)
        REFERENCES sessions(id)
        ON DELETE SET NULL,

    FOREIGN KEY (ticket_id)
        REFERENCES admin_tickets(id)
        ON DELETE SET NULL,

    CHECK (buyer_type IN ('retail', 'b2b')),
    CHECK (fulfillment_method IN ('lapak', 'warehouse', 'delivery')),
    CHECK (schedule_type IN ('today', 'tomorrow')),
    CHECK (status IN ('waiting_confirmation', 'confirmed', 'completed', 'cancelled'))
);

CREATE INDEX IF NOT EXISTS idx_orders_status
ON orders(status);

CREATE INDEX IF NOT EXISTS idx_orders_customer
ON orders(customer_id);


-- =====================================
-- 8. PROMOS (PROMO AKTIF SEDERHANA)
-- =====================================

CREATE TABLE IF NOT EXISTS promos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    max_orders INTEGER,
    used_orders INTEGER NOT NULL DEFAULT 0,
    fulfillment_scope TEXT NOT NULL DEFAULT 'all',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT,

    CHECK (is_active IN (0, 1)),
    CHECK (max_orders IS NULL OR max_orders > 0),
    CHECK (used_orders >= 0),
    CHECK (fulfillment_scope IN ('all', 'pickup', 'delivery'))
);


-- =====================================
-- 9. STORE STATUS (TOKO LIBUR / TUTUP SEMENTARA)
-- =====================================

CREATE TABLE IF NOT EXISTS store_status (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    is_closed INTEGER NOT NULL DEFAULT 0,
    reason TEXT,
    reopen_date TEXT,
    allow_po INTEGER NOT NULL DEFAULT 1,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT,

    CHECK (is_closed IN (0, 1)),
    CHECK (allow_po IN (0, 1))
);


-- =====================================
-- END OF DATABASE SCHEMA
-- =====================================
