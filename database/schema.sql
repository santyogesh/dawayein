--
-- PostgreSQL database dump
--

\restrict zExjkg8pSaBv0cXRRJdfFBinCZWclhEC8RbvgBqDJCN0bpO84GaPxDweCwyHBFw

-- Dumped from database version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)
-- Dumped by pg_dump version 16.15 (Ubuntu 16.15-0ubuntu0.24.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: stock_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.stock_status AS ENUM (
    'available',
    'low_stock',
    'out_of_stock'
);


--
-- Name: tenant_role; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.tenant_role AS ENUM (
    'owner',
    'staff'
);


--
-- Name: tenant_status; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.tenant_status AS ENUM (
    'pending_verification',
    'active',
    'rejected',
    'suspended'
);


--
-- Name: dawayein_block_mutation(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.dawayein_block_mutation() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
      RAISE EXCEPTION 'stock publications are immutable (table %)', TG_TABLE_NAME;
    END; $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: auth_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_sessions (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    refresh_hash character varying(128) NOT NULL,
    device_name character varying(120),
    platform character varying(20),
    push_token character varying(255),
    created_at timestamp with time zone NOT NULL,
    last_used_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone
);


--
-- Name: document_storage; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.document_storage (
    id uuid NOT NULL,
    tenant_id uuid,
    uploaded_by uuid,
    kind character varying(40) NOT NULL,
    storage_key character varying(400) NOT NULL,
    content_type character varying(100) NOT NULL,
    size_bytes integer NOT NULL,
    sha256 character varying(64) NOT NULL,
    is_public boolean NOT NULL,
    scan_status character varying(20) NOT NULL,
    verification_status character varying(20) NOT NULL,
    expires_on date,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: medicine_batches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.medicine_batches (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    medicine_id uuid NOT NULL,
    batch_number character varying(60) NOT NULL,
    expiry_date date,
    quantity integer NOT NULL,
    purchase_price numeric(10,2),
    supplier_name character varying(200),
    purchase_invoice_ref character varying(80),
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: medicines; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.medicines (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    name character varying(200) NOT NULL,
    brand_name character varying(200),
    generic_name character varying(200),
    composition text,
    strength character varying(80),
    dosage_form character varying(60),
    pack_size character varying(60),
    manufacturer character varying(200),
    barcode character varying(64),
    schedule character varying(10),
    mrp numeric(10,2),
    selling_price numeric(10,2),
    ptr numeric(10,2),
    dedupe_key character varying(400) NOT NULL,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: notification_preferences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notification_preferences (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    prefs json NOT NULL
);


--
-- Name: notifications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    user_id uuid,
    kind character varying(40) NOT NULL,
    title character varying(200) NOT NULL,
    body text NOT NULL,
    dedupe_key character varying(120) NOT NULL,
    read_at timestamp with time zone,
    push_sent_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: operational_inventory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.operational_inventory (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    medicine_id uuid NOT NULL,
    quantity integer NOT NULL,
    low_stock_threshold integer NOT NULL,
    status_override public.stock_status,
    version integer NOT NULL,
    last_modified_at timestamp with time zone NOT NULL,
    last_modified_by uuid
);


--
-- Name: otp_codes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.otp_codes (
    id uuid NOT NULL,
    mobile character varying(15) NOT NULL,
    code_hash character varying(255) NOT NULL,
    purpose character varying(20) NOT NULL,
    attempts integer NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    consumed_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: payments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.payments (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    plan character varying(20) NOT NULL,
    amount_paise integer NOT NULL,
    currency character varying(3) NOT NULL,
    status character varying(20) NOT NULL,
    provider character varying(30) NOT NULL,
    provider_order_id character varying(120),
    provider_payment_id character varying(120),
    payer_note text,
    admin_note text,
    created_by uuid,
    reviewed_by uuid,
    paid_at timestamp with time zone,
    period_start date,
    period_end date,
    raw json NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: pharmacies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pharmacies (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    name character varying(160) NOT NULL,
    licence_holder_name character varying(160),
    licence_holder_address text,
    address_line text,
    locality character varying(120),
    district character varying(80),
    state character varying(60) NOT NULL,
    pincode character varying(6),
    latitude numeric(9,6),
    longitude numeric(9,6),
    phone character varying(15),
    whatsapp character varying(15),
    email character varying(255),
    business_hours json,
    logo_document_id uuid,
    gstin character varying(15),
    is_demo boolean NOT NULL,
    profile_verification character varying(20) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    theme json
);


--
-- Name: pharmacists; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pharmacists (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    full_name character varying(160) NOT NULL,
    registration_number character varying(60) NOT NULL,
    pharmacy_council character varying(120) NOT NULL,
    qualification character varying(60),
    photo_document_id uuid,
    is_primary boolean NOT NULL,
    verification_status character varying(20) NOT NULL,
    verified_at timestamp with time zone,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: pharmacy_licences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pharmacy_licences (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    licence_number character varying(80) NOT NULL,
    licence_form character varying(30),
    issuing_authority character varying(160),
    valid_from date,
    valid_until date,
    document_id uuid,
    verification_status character varying(20) NOT NULL,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: platform_audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_audit_logs (
    id uuid NOT NULL,
    actor_user_id uuid,
    tenant_id uuid,
    action character varying(60) NOT NULL,
    entity character varying(60),
    entity_id character varying(60),
    detail json NOT NULL,
    ip_address character varying(45),
    created_at timestamp with time zone NOT NULL
);


--
-- Name: platform_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_settings (
    key character varying(60) NOT NULL,
    value json NOT NULL,
    updated_by uuid,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: publication_audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.publication_audit_logs (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    publication_id uuid,
    user_id uuid,
    action character varying(40) NOT NULL,
    detail json NOT NULL,
    ip_address character varying(45),
    created_at timestamp with time zone NOT NULL
);


--
-- Name: published_inventory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.published_inventory (
    id uuid NOT NULL,
    publication_id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    medicine_id uuid,
    name character varying(200) NOT NULL,
    brand_name character varying(200),
    generic_name character varying(200),
    composition text,
    strength character varying(80),
    dosage_form character varying(60),
    pack_size character varying(60),
    manufacturer character varying(200),
    availability character varying(20) NOT NULL,
    mrp numeric(10,2),
    selling_price numeric(10,2),
    ptr numeric(10,2)
);


--
-- Name: regulatory_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.regulatory_configs (
    id uuid NOT NULL,
    region character varying(10) NOT NULL,
    version integer NOT NULL,
    config json NOT NULL,
    change_note text NOT NULL,
    created_by uuid,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: stock_import_errors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_import_errors (
    id uuid NOT NULL,
    import_id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    row_number integer NOT NULL,
    field character varying(60),
    message text NOT NULL,
    severity character varying(10) NOT NULL
);


--
-- Name: stock_imports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_imports (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    uploaded_by uuid NOT NULL,
    filename character varying(255) NOT NULL,
    file_sha256 character varying(64) NOT NULL,
    status character varying(20) NOT NULL,
    column_mapping json NOT NULL,
    total_rows integer NOT NULL,
    valid_rows integer NOT NULL,
    error_rows integer NOT NULL,
    duplicate_rows integer NOT NULL,
    to_create integer NOT NULL,
    to_update integer NOT NULL,
    parsed_rows json NOT NULL,
    applied_at timestamp with time zone,
    applied_by uuid,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: stock_publications; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.stock_publications (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    version integer NOT NULL,
    idempotency_key character varying(80) NOT NULL,
    content_hash character varying(64) NOT NULL,
    item_count integer NOT NULL,
    available_count integer NOT NULL,
    published_by uuid NOT NULL,
    published_by_name character varying(160),
    published_at timestamp with time zone NOT NULL,
    owner_confirmation text NOT NULL,
    regulatory_config_version integer NOT NULL,
    client_platform character varying(20)
);


--
-- Name: subscriptions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subscriptions (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    plan character varying(20) NOT NULL,
    status character varying(20) NOT NULL,
    current_period_end date,
    payment_status character varying(20) NOT NULL,
    feature_limits json NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: tenant_domains; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenant_domains (
    id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    domain character varying(255) NOT NULL,
    kind character varying(20) NOT NULL,
    verified_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: tenants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenants (
    id uuid NOT NULL,
    slug character varying(80) NOT NULL,
    status public.tenant_status NOT NULL,
    category character varying(30) NOT NULL,
    status_reason text,
    deleted_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: user_tenant_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_tenant_roles (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    tenant_id uuid NOT NULL,
    role public.tenant_role NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    mobile character varying(15) NOT NULL,
    full_name character varying(120),
    email character varying(255),
    pin_hash character varying(255),
    is_super_admin boolean NOT NULL,
    is_active boolean NOT NULL,
    mobile_verified_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    password_hash character varying(255)
);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: auth_sessions auth_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_pkey PRIMARY KEY (id);


--
-- Name: auth_sessions auth_sessions_refresh_hash_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_refresh_hash_key UNIQUE (refresh_hash);


--
-- Name: document_storage document_storage_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_storage
    ADD CONSTRAINT document_storage_pkey PRIMARY KEY (id);


--
-- Name: document_storage document_storage_storage_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_storage
    ADD CONSTRAINT document_storage_storage_key_key UNIQUE (storage_key);


--
-- Name: medicine_batches medicine_batches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicine_batches
    ADD CONSTRAINT medicine_batches_pkey PRIMARY KEY (id);


--
-- Name: medicine_batches medicine_batches_tenant_id_medicine_id_batch_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicine_batches
    ADD CONSTRAINT medicine_batches_tenant_id_medicine_id_batch_number_key UNIQUE (tenant_id, medicine_id, batch_number);


--
-- Name: medicines medicines_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicines
    ADD CONSTRAINT medicines_pkey PRIMARY KEY (id);


--
-- Name: notification_preferences notification_preferences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_pkey PRIMARY KEY (id);


--
-- Name: notification_preferences notification_preferences_user_id_tenant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_user_id_tenant_id_key UNIQUE (user_id, tenant_id);


--
-- Name: notifications notifications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_pkey PRIMARY KEY (id);


--
-- Name: notifications notifications_tenant_id_dedupe_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_tenant_id_dedupe_key_key UNIQUE (tenant_id, dedupe_key);


--
-- Name: operational_inventory operational_inventory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operational_inventory
    ADD CONSTRAINT operational_inventory_pkey PRIMARY KEY (id);


--
-- Name: operational_inventory operational_inventory_tenant_id_medicine_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operational_inventory
    ADD CONSTRAINT operational_inventory_tenant_id_medicine_id_key UNIQUE (tenant_id, medicine_id);


--
-- Name: otp_codes otp_codes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.otp_codes
    ADD CONSTRAINT otp_codes_pkey PRIMARY KEY (id);


--
-- Name: payments payments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_pkey PRIMARY KEY (id);


--
-- Name: payments payments_provider_provider_order_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_provider_provider_order_id_key UNIQUE (provider, provider_order_id);


--
-- Name: pharmacies pharmacies_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacies
    ADD CONSTRAINT pharmacies_pkey PRIMARY KEY (id);


--
-- Name: pharmacies pharmacies_tenant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacies
    ADD CONSTRAINT pharmacies_tenant_id_key UNIQUE (tenant_id);


--
-- Name: pharmacists pharmacists_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacists
    ADD CONSTRAINT pharmacists_pkey PRIMARY KEY (id);


--
-- Name: pharmacy_licences pharmacy_licences_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacy_licences
    ADD CONSTRAINT pharmacy_licences_pkey PRIMARY KEY (id);


--
-- Name: pharmacy_licences pharmacy_licences_tenant_id_licence_number_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacy_licences
    ADD CONSTRAINT pharmacy_licences_tenant_id_licence_number_key UNIQUE (tenant_id, licence_number);


--
-- Name: platform_audit_logs platform_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_audit_logs
    ADD CONSTRAINT platform_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: platform_settings platform_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_settings
    ADD CONSTRAINT platform_settings_pkey PRIMARY KEY (key);


--
-- Name: publication_audit_logs publication_audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_audit_logs
    ADD CONSTRAINT publication_audit_logs_pkey PRIMARY KEY (id);


--
-- Name: published_inventory published_inventory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.published_inventory
    ADD CONSTRAINT published_inventory_pkey PRIMARY KEY (id);


--
-- Name: regulatory_configs regulatory_configs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.regulatory_configs
    ADD CONSTRAINT regulatory_configs_pkey PRIMARY KEY (id);


--
-- Name: regulatory_configs regulatory_configs_region_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.regulatory_configs
    ADD CONSTRAINT regulatory_configs_region_version_key UNIQUE (region, version);


--
-- Name: stock_import_errors stock_import_errors_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_import_errors
    ADD CONSTRAINT stock_import_errors_pkey PRIMARY KEY (id);


--
-- Name: stock_imports stock_imports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_imports
    ADD CONSTRAINT stock_imports_pkey PRIMARY KEY (id);


--
-- Name: stock_publications stock_publications_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_publications
    ADD CONSTRAINT stock_publications_pkey PRIMARY KEY (id);


--
-- Name: stock_publications stock_publications_tenant_id_idempotency_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_publications
    ADD CONSTRAINT stock_publications_tenant_id_idempotency_key_key UNIQUE (tenant_id, idempotency_key);


--
-- Name: stock_publications stock_publications_tenant_id_version_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_publications
    ADD CONSTRAINT stock_publications_tenant_id_version_key UNIQUE (tenant_id, version);


--
-- Name: subscriptions subscriptions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_pkey PRIMARY KEY (id);


--
-- Name: subscriptions subscriptions_tenant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_tenant_id_key UNIQUE (tenant_id);


--
-- Name: tenant_domains tenant_domains_domain_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_domains
    ADD CONSTRAINT tenant_domains_domain_key UNIQUE (domain);


--
-- Name: tenant_domains tenant_domains_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_domains
    ADD CONSTRAINT tenant_domains_pkey PRIMARY KEY (id);


--
-- Name: tenants tenants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenants
    ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);


--
-- Name: medicines uq_medicine_tenant_dedupe; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicines
    ADD CONSTRAINT uq_medicine_tenant_dedupe UNIQUE (tenant_id, dedupe_key);


--
-- Name: user_tenant_roles user_tenant_roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_tenant_roles
    ADD CONSTRAINT user_tenant_roles_pkey PRIMARY KEY (id);


--
-- Name: user_tenant_roles user_tenant_roles_user_id_tenant_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_tenant_roles
    ADD CONSTRAINT user_tenant_roles_user_id_tenant_id_key UNIQUE (user_id, tenant_id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: ix_auth_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_auth_sessions_user_id ON public.auth_sessions USING btree (user_id);


--
-- Name: ix_document_storage_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_document_storage_tenant_id ON public.document_storage USING btree (tenant_id);


--
-- Name: ix_medicine_batches_medicine_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_medicine_batches_medicine_id ON public.medicine_batches USING btree (medicine_id);


--
-- Name: ix_medicine_batches_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_medicine_batches_tenant_id ON public.medicine_batches USING btree (tenant_id);


--
-- Name: ix_medicines_barcode; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_medicines_barcode ON public.medicines USING btree (barcode);


--
-- Name: ix_medicines_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_medicines_tenant_id ON public.medicines USING btree (tenant_id);


--
-- Name: ix_medicines_tenant_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_medicines_tenant_name ON public.medicines USING btree (tenant_id, name);


--
-- Name: ix_notifications_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_tenant_id ON public.notifications USING btree (tenant_id);


--
-- Name: ix_operational_inventory_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_operational_inventory_tenant_id ON public.operational_inventory USING btree (tenant_id);


--
-- Name: ix_otp_codes_mobile; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_otp_codes_mobile ON public.otp_codes USING btree (mobile);


--
-- Name: ix_payments_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_payments_status ON public.payments USING btree (status);


--
-- Name: ix_payments_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_payments_tenant_id ON public.payments USING btree (tenant_id);


--
-- Name: ix_pharmacies_district; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pharmacies_district ON public.pharmacies USING btree (district);


--
-- Name: ix_pharmacists_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pharmacists_tenant_id ON public.pharmacists USING btree (tenant_id);


--
-- Name: ix_pharmacy_licences_licence_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pharmacy_licences_licence_number ON public.pharmacy_licences USING btree (licence_number);


--
-- Name: ix_pharmacy_licences_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pharmacy_licences_tenant_id ON public.pharmacy_licences USING btree (tenant_id);


--
-- Name: ix_platform_audit_logs_action; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_audit_logs_action ON public.platform_audit_logs USING btree (action);


--
-- Name: ix_platform_audit_logs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_audit_logs_created_at ON public.platform_audit_logs USING btree (created_at);


--
-- Name: ix_platform_audit_logs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_platform_audit_logs_tenant_id ON public.platform_audit_logs USING btree (tenant_id);


--
-- Name: ix_pubinv_pub_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_pubinv_pub_name ON public.published_inventory USING btree (publication_id, name);


--
-- Name: ix_publication_audit_logs_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_publication_audit_logs_tenant_id ON public.publication_audit_logs USING btree (tenant_id);


--
-- Name: ix_published_inventory_publication_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_published_inventory_publication_id ON public.published_inventory USING btree (publication_id);


--
-- Name: ix_published_inventory_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_published_inventory_tenant_id ON public.published_inventory USING btree (tenant_id);


--
-- Name: ix_stock_import_errors_import_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stock_import_errors_import_id ON public.stock_import_errors USING btree (import_id);


--
-- Name: ix_stock_import_errors_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stock_import_errors_tenant_id ON public.stock_import_errors USING btree (tenant_id);


--
-- Name: ix_stock_imports_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stock_imports_tenant_id ON public.stock_imports USING btree (tenant_id);


--
-- Name: ix_stock_publications_published_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stock_publications_published_at ON public.stock_publications USING btree (published_at);


--
-- Name: ix_stock_publications_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_stock_publications_tenant_id ON public.stock_publications USING btree (tenant_id);


--
-- Name: ix_tenant_domains_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tenant_domains_tenant_id ON public.tenant_domains USING btree (tenant_id);


--
-- Name: ix_tenants_slug; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_tenants_slug ON public.tenants USING btree (slug);


--
-- Name: ix_user_tenant_roles_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_tenant_roles_tenant_id ON public.user_tenant_roles USING btree (tenant_id);


--
-- Name: ix_user_tenant_roles_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_user_tenant_roles_user_id ON public.user_tenant_roles USING btree (user_id);


--
-- Name: ix_users_mobile; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX ix_users_mobile ON public.users USING btree (mobile);


--
-- Name: published_inventory published_inventory_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER published_inventory_immutable BEFORE DELETE OR UPDATE ON public.published_inventory FOR EACH ROW EXECUTE FUNCTION public.dawayein_block_mutation();


--
-- Name: stock_publications stock_publications_immutable; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER stock_publications_immutable BEFORE DELETE OR UPDATE ON public.stock_publications FOR EACH ROW EXECUTE FUNCTION public.dawayein_block_mutation();


--
-- Name: auth_sessions auth_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_sessions
    ADD CONSTRAINT auth_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: document_storage document_storage_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_storage
    ADD CONSTRAINT document_storage_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: document_storage document_storage_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.document_storage
    ADD CONSTRAINT document_storage_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: medicine_batches medicine_batches_medicine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicine_batches
    ADD CONSTRAINT medicine_batches_medicine_id_fkey FOREIGN KEY (medicine_id) REFERENCES public.medicines(id) ON DELETE CASCADE;


--
-- Name: medicine_batches medicine_batches_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicine_batches
    ADD CONSTRAINT medicine_batches_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: medicines medicines_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.medicines
    ADD CONSTRAINT medicines_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: notification_preferences notification_preferences_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: notification_preferences notification_preferences_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notification_preferences
    ADD CONSTRAINT notification_preferences_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: notifications notifications_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: notifications notifications_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications
    ADD CONSTRAINT notifications_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: operational_inventory operational_inventory_last_modified_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operational_inventory
    ADD CONSTRAINT operational_inventory_last_modified_by_fkey FOREIGN KEY (last_modified_by) REFERENCES public.users(id);


--
-- Name: operational_inventory operational_inventory_medicine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operational_inventory
    ADD CONSTRAINT operational_inventory_medicine_id_fkey FOREIGN KEY (medicine_id) REFERENCES public.medicines(id) ON DELETE CASCADE;


--
-- Name: operational_inventory operational_inventory_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.operational_inventory
    ADD CONSTRAINT operational_inventory_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: payments payments_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: payments payments_reviewed_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_reviewed_by_fkey FOREIGN KEY (reviewed_by) REFERENCES public.users(id);


--
-- Name: payments payments_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: pharmacies pharmacies_logo_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacies
    ADD CONSTRAINT pharmacies_logo_document_id_fkey FOREIGN KEY (logo_document_id) REFERENCES public.document_storage(id);


--
-- Name: pharmacies pharmacies_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacies
    ADD CONSTRAINT pharmacies_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: pharmacists pharmacists_photo_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacists
    ADD CONSTRAINT pharmacists_photo_document_id_fkey FOREIGN KEY (photo_document_id) REFERENCES public.document_storage(id);


--
-- Name: pharmacists pharmacists_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacists
    ADD CONSTRAINT pharmacists_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: pharmacy_licences pharmacy_licences_document_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacy_licences
    ADD CONSTRAINT pharmacy_licences_document_id_fkey FOREIGN KEY (document_id) REFERENCES public.document_storage(id);


--
-- Name: pharmacy_licences pharmacy_licences_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pharmacy_licences
    ADD CONSTRAINT pharmacy_licences_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: platform_audit_logs platform_audit_logs_actor_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_audit_logs
    ADD CONSTRAINT platform_audit_logs_actor_user_id_fkey FOREIGN KEY (actor_user_id) REFERENCES public.users(id);


--
-- Name: platform_audit_logs platform_audit_logs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_audit_logs
    ADD CONSTRAINT platform_audit_logs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE SET NULL;


--
-- Name: platform_settings platform_settings_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_settings
    ADD CONSTRAINT platform_settings_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES public.users(id);


--
-- Name: publication_audit_logs publication_audit_logs_publication_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_audit_logs
    ADD CONSTRAINT publication_audit_logs_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES public.stock_publications(id);


--
-- Name: publication_audit_logs publication_audit_logs_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_audit_logs
    ADD CONSTRAINT publication_audit_logs_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: publication_audit_logs publication_audit_logs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.publication_audit_logs
    ADD CONSTRAINT publication_audit_logs_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: published_inventory published_inventory_medicine_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.published_inventory
    ADD CONSTRAINT published_inventory_medicine_id_fkey FOREIGN KEY (medicine_id) REFERENCES public.medicines(id) ON DELETE SET NULL;


--
-- Name: published_inventory published_inventory_publication_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.published_inventory
    ADD CONSTRAINT published_inventory_publication_id_fkey FOREIGN KEY (publication_id) REFERENCES public.stock_publications(id) ON DELETE RESTRICT;


--
-- Name: published_inventory published_inventory_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.published_inventory
    ADD CONSTRAINT published_inventory_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: regulatory_configs regulatory_configs_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.regulatory_configs
    ADD CONSTRAINT regulatory_configs_created_by_fkey FOREIGN KEY (created_by) REFERENCES public.users(id);


--
-- Name: stock_import_errors stock_import_errors_import_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_import_errors
    ADD CONSTRAINT stock_import_errors_import_id_fkey FOREIGN KEY (import_id) REFERENCES public.stock_imports(id) ON DELETE CASCADE;


--
-- Name: stock_import_errors stock_import_errors_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_import_errors
    ADD CONSTRAINT stock_import_errors_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: stock_imports stock_imports_applied_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_imports
    ADD CONSTRAINT stock_imports_applied_by_fkey FOREIGN KEY (applied_by) REFERENCES public.users(id);


--
-- Name: stock_imports stock_imports_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_imports
    ADD CONSTRAINT stock_imports_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: stock_imports stock_imports_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_imports
    ADD CONSTRAINT stock_imports_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES public.users(id);


--
-- Name: stock_publications stock_publications_published_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_publications
    ADD CONSTRAINT stock_publications_published_by_fkey FOREIGN KEY (published_by) REFERENCES public.users(id);


--
-- Name: stock_publications stock_publications_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.stock_publications
    ADD CONSTRAINT stock_publications_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE RESTRICT;


--
-- Name: subscriptions subscriptions_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscriptions
    ADD CONSTRAINT subscriptions_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: tenant_domains tenant_domains_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenant_domains
    ADD CONSTRAINT tenant_domains_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: user_tenant_roles user_tenant_roles_tenant_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_tenant_roles
    ADD CONSTRAINT user_tenant_roles_tenant_id_fkey FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;


--
-- Name: user_tenant_roles user_tenant_roles_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_tenant_roles
    ADD CONSTRAINT user_tenant_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict zExjkg8pSaBv0cXRRJdfFBinCZWclhEC8RbvgBqDJCN0bpO84GaPxDweCwyHBFw

