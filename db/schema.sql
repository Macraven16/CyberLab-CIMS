-- =====================================================================
-- CyberLab CIMS — Local PC Testing Edition
-- Core schema (13 tables), append-only Chain of Custody with SHA-256
-- hash chaining, ISO/IEC 17025 gates enforced in the database.
-- Plus the agency request portal (tables 14-15: service_requests,
-- request_items), which sits in front of the core and never alters it.
--
-- Executed by seed_local.py as the OWNER role (cims_owner). The API runs
-- as the least-privilege role cims_app (see grants at the bottom).
-- Re-running this file drops and recreates everything in schema "cims".
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;

DROP SCHEMA IF EXISTS cims CASCADE;
CREATE SCHEMA cims;
SET search_path = cims, public;

-- ---------------------------------------------------------------------
-- Enumerations
-- ---------------------------------------------------------------------
CREATE TYPE lab_role AS ENUM ('LAB_MANAGER','CUSTODIAN','DEFR','DES','REVIEWER','AUDITOR','REQUESTER');
CREATE TYPE case_status AS ENUM (
  'Intake','Queued','Pending Reprocessing',      -- Pending
  'In Examination','Peer Review',                -- Ongoing
  'Completed','Released'                         -- Finished
);
CREATE TYPE discipline AS ENUM ('mobile','computer','network','cloud');

CREATE SEQUENCE case_number_seq START 1;
CREATE TYPE request_status AS ENUM ('submitted','triaged','accepted','rejected','converted');
CREATE SEQUENCE request_number_seq START 1;

-- 1. users ---------------------------------------------------------------
CREATE TABLE users (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email         text NOT NULL UNIQUE,
  full_name     text NOT NULL,
  role          lab_role NOT NULL,
  badge_number  text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  pin_hash      text NOT NULL,
  active        boolean NOT NULL DEFAULT true,
  created_at    timestamptz NOT NULL DEFAULT now()
);

-- 2. certifications (ISO/IEC 17025 Clause 6.2 personnel competence) ------
CREATE TABLE certifications (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users(id),
  discipline  discipline NOT NULL,
  name        text NOT NULL,
  issuer      text NOT NULL,
  issued_on   date NOT NULL,
  expires_on  date NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- 3. cases ---------------------------------------------------------------
CREATE TABLE cases (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_number       text NOT NULL UNIQUE,
  title             text NOT NULL,
  description       text NOT NULL DEFAULT '',
  discipline        discipline NOT NULL,
  priority          text NOT NULL DEFAULT 'Normal' CHECK (priority IN ('Low','Normal','High','Urgent')),
  status            case_status NOT NULL DEFAULT 'Intake',
  requesting_agency text NOT NULL DEFAULT '',
  offence           text NOT NULL DEFAULT '',
  created_by        uuid NOT NULL REFERENCES users(id),
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  closed_at         timestamptz
);

-- 4. case_assignments (history preserved; rows are ended, never deleted) --
CREATE TABLE case_assignments (
  id           bigserial PRIMARY KEY,
  case_id      uuid NOT NULL REFERENCES cases(id),
  user_id      uuid NOT NULL REFERENCES users(id),
  assignment   text NOT NULL CHECK (assignment IN ('lead','support')),
  assigned_by  uuid NOT NULL REFERENCES users(id),
  assigned_at  timestamptz NOT NULL DEFAULT now(),
  reason       text NOT NULL DEFAULT '',
  ended_at     timestamptz,
  ended_by     uuid REFERENCES users(id),
  end_reason   text
);
CREATE UNIQUE INDEX one_active_lead ON case_assignments(case_id) WHERE assignment = 'lead' AND ended_at IS NULL;

-- 5. case_entities (suspects / victims / IPs / wallets ...) --------------
CREATE TABLE case_entities (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id     uuid NOT NULL REFERENCES cases(id),
  entity_type text NOT NULL CHECK (entity_type IN ('suspect','victim','witness','ip_address','crypto_wallet','email','phone','domain','other')),
  value       text NOT NULL,
  notes       text NOT NULL DEFAULT '',
  created_by  uuid NOT NULL REFERENCES users(id),
  created_at  timestamptz NOT NULL DEFAULT now()
);

-- 6. lab_equipment (Clause 6.4 / 6.5 calibration) -------------------------
CREATE TABLE lab_equipment (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  asset_tag        text NOT NULL UNIQUE,
  name             text NOT NULL,
  equipment_type   text NOT NULL CHECK (equipment_type IN ('write_blocker','workstation','mobile_kit','imager')),
  make_model       text NOT NULL,
  serial_number    text NOT NULL,
  last_calibrated  date NOT NULL,
  calibration_due  date NOT NULL,
  status           text NOT NULL DEFAULT 'in_service' CHECK (status IN ('in_service','out_of_service')),
  notes            text NOT NULL DEFAULT ''
);

-- 7. exhibits ------------------------------------------------------------
CREATE TABLE exhibits (
  id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  exhibit_number      text NOT NULL UNIQUE,
  case_id             uuid NOT NULL REFERENCES cases(id),
  category            text NOT NULL CHECK (category IN ('smartphone','laptop','desktop','ssd','hdd','usb','tablet','sim_card','memory_card','other')),
  make                text NOT NULL DEFAULT '',
  model               text NOT NULL DEFAULT '',
  serial_imei         text NOT NULL DEFAULT '',
  description         text NOT NULL DEFAULT '',
  tamper_seal_no      text NOT NULL DEFAULT '',
  seal_intact         boolean NOT NULL DEFAULT true,
  requires_faraday    boolean NOT NULL DEFAULT false,
  vault               text NOT NULL DEFAULT 'Vault A',
  rack                text,
  shelf               text,
  locker              text,
  intake_photo_uri    text,
  status              text NOT NULL DEFAULT 'in_vault' CHECK (status IN ('in_vault','checked_out','released')),
  current_holder_id   uuid REFERENCES users(id),
  reprocessing_status text NOT NULL DEFAULT 'none' CHECK (reprocessing_status IN ('none','encrypted','locked','queued','in_progress','unlocked','failed')),
  registered_by       uuid NOT NULL REFERENCES users(id),
  created_at          timestamptz NOT NULL DEFAULT now()
);

-- 8. chain_of_custody (APPEND-ONLY, SHA-256 hash chained per exhibit) -----
CREATE TABLE chain_of_custody (
  id                    bigserial PRIMARY KEY,
  exhibit_id            uuid NOT NULL REFERENCES exhibits(id),
  action                text NOT NULL CHECK (action IN ('intake','transfer','check_out','check_in','vault_audit','release')),
  from_user_id          uuid REFERENCES users(id),
  to_user_id            uuid REFERENCES users(id),
  location              text NOT NULL DEFAULT '',
  notes                 text NOT NULL DEFAULT '',
  releasing_pin_ok      boolean NOT NULL DEFAULT false,
  receiving_pin_ok      boolean NOT NULL DEFAULT false,
  recorded_by           uuid NOT NULL REFERENCES users(id),
  event_at              timestamptz NOT NULL DEFAULT now(),
  prev_row_hash         char(64) NOT NULL,
  row_hash              char(64) NOT NULL
);
CREATE INDEX coc_exhibit_idx ON chain_of_custody(exhibit_id, id);

-- 9. officer_work_logs (APPEND-ONLY; badge + UTC stamped by trigger) ------
CREATE TABLE officer_work_logs (
  id            bigserial PRIMARY KEY,
  case_id       uuid NOT NULL REFERENCES cases(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  badge_number  text NOT NULL,
  entry_type    text NOT NULL CHECK (entry_type IN ('work_update','field_update','acquisition','exam_note','status_note')),
  hours         numeric(5,2) NOT NULL DEFAULT 0 CHECK (hours >= 0 AND hours <= 24),
  notes         text NOT NULL,
  exhibit_id    uuid REFERENCES exhibits(id),
  equipment_id  uuid REFERENCES lab_equipment(id),
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX owl_case_idx ON officer_work_logs(case_id, created_at DESC);

-- 10. evidence_files (forensic images / sample files; APPEND-ONLY) -------
CREATE TABLE evidence_files (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          uuid NOT NULL REFERENCES cases(id),
  exhibit_id       uuid REFERENCES exhibits(id),
  filename         text NOT NULL,
  size_bytes       bigint NOT NULL,
  sha256           char(64) NOT NULL,
  md5              char(32) NOT NULL,
  storage_backend  text NOT NULL,
  storage_uri      text NOT NULL,
  notes            text NOT NULL DEFAULT '',
  content_type     text NOT NULL DEFAULT 'application/octet-stream',
  source           text NOT NULL DEFAULT '',   -- e.g. 'Cellebrite UFED', 'Scene photograph'
  uploaded_by      uuid NOT NULL REFERENCES users(id),
  uploaded_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX evf_case_idx ON evidence_files(case_id, uploaded_at DESC);

-- 11. peer_reviews (two-stage Technical + Administrative) -----------------
CREATE TABLE peer_reviews (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id      uuid NOT NULL REFERENCES cases(id),
  stage        text NOT NULL CHECK (stage IN ('technical','administrative')),
  reviewer_id  uuid NOT NULL REFERENCES users(id),
  decision     text NOT NULL DEFAULT 'pending' CHECK (decision IN ('pending','approved','rejected')),
  comments     text NOT NULL DEFAULT '',
  assigned_by  uuid NOT NULL REFERENCES users(id),
  assigned_at  timestamptz NOT NULL DEFAULT now(),
  decided_at   timestamptz
);

-- 12. nonconforming_work (Clauses 7.9 – 7.11) -----------------------------
CREATE TABLE nonconforming_work (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id      uuid NOT NULL REFERENCES cases(id),
  exhibit_id   uuid REFERENCES exhibits(id),
  title        text NOT NULL,
  description  text NOT NULL,
  clause       text NOT NULL DEFAULT '7.10',
  severity     text NOT NULL DEFAULT 'Major' CHECK (severity IN ('Minor','Major','Critical')),
  status       text NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved')),
  raised_by    uuid NOT NULL REFERENCES users(id),
  raised_at    timestamptz NOT NULL DEFAULT now(),
  resolution   text,
  resolved_by  uuid REFERENCES users(id),
  resolved_at  timestamptz
);

-- 13. audit_log (APPEND-ONLY system audit trail) --------------------------
CREATE TABLE audit_log (
  id           bigserial PRIMARY KEY,
  at           timestamptz NOT NULL DEFAULT now(),
  user_id      uuid REFERENCES users(id),
  badge_number text,
  role         text,
  action       text NOT NULL,
  entity_type  text,
  entity_id    text,
  outcome      text NOT NULL DEFAULT 'success',
  detail       jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX audit_at_idx ON audit_log(at DESC);

-- =====================================================================
-- Agency request portal (external examination requests)
-- An investigating officer from a requesting agency submits a request and
-- declares the items they will deliver. The lab triages it and converts it
-- into a case; declared items are linked to exhibits when the custodian
-- receives them at intake (chain of custody starts there, not here).
-- =====================================================================

-- 14. service_requests ---------------------------------------------------
CREATE TABLE service_requests (
  id                     uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_number         text NOT NULL UNIQUE,
  submitted_by           uuid NOT NULL REFERENCES users(id),
  requesting_agency      text NOT NULL,
  officer_name           text NOT NULL,
  officer_contact        text NOT NULL,
  offence                text NOT NULL,
  urgency                text NOT NULL DEFAULT 'Normal' CHECK (urgency IN ('Low','Normal','High','Urgent')),
  discipline             discipline NOT NULL DEFAULT 'computer',
  requested_examinations text NOT NULL,
  legal_authority        text NOT NULL,          -- warrant / court order / production order reference
  summary                text NOT NULL DEFAULT '',
  entities               jsonb NOT NULL DEFAULT '[]'::jsonb,  -- [{entity_type, value, notes}]
  status                 request_status NOT NULL DEFAULT 'submitted',
  comments               jsonb NOT NULL DEFAULT '[]'::jsonb,  -- triage thread [{at, by_name, by_badge, role, text, internal}]
  decision_reason        text,
  decided_by             uuid REFERENCES users(id),
  decided_at             timestamptz,
  case_id                uuid UNIQUE REFERENCES cases(id),
  converted_by           uuid REFERENCES users(id),
  converted_at           timestamptz,
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX sr_submitter_idx ON service_requests(submitted_by, created_at DESC);
CREATE INDEX sr_status_idx ON service_requests(status, created_at DESC);

-- 15. request_items (declared items; linked to an exhibit once received) --
CREATE TABLE request_items (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id   uuid NOT NULL REFERENCES service_requests(id),
  item_no      int NOT NULL,
  category     text NOT NULL CHECK (category IN ('smartphone','laptop','desktop','ssd','hdd','usb','tablet','sim_card','memory_card','other')),
  make         text NOT NULL DEFAULT '',
  model        text NOT NULL DEFAULT '',
  serial_imei  text NOT NULL DEFAULT '',
  seal_no      text NOT NULL DEFAULT '',
  description  text NOT NULL DEFAULT '',
  exhibit_id   uuid UNIQUE REFERENCES exhibits(id),
  UNIQUE (request_id, item_no)
);

-- =====================================================================
-- Court-ready expert reports (controlled documents)
-- Draft → in_review (examiner signs) → approved (independent technical
-- reviewer signs) → issued (Lab Manager authorises; PDF frozen, SHA-256
-- recorded). Issued reports are never edited: amendments create a new
-- version that supersedes the old one, which stays on record.
-- =====================================================================
CREATE SEQUENCE court_report_seq START 1;

-- 16. court_reports ------------------------------------------------------
CREATE TABLE court_reports (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  report_number    text NOT NULL,                 -- GPS-CCU-CR-YYYY-NNNN, shared by all versions
  version          int  NOT NULL DEFAULT 1 CHECK (version >= 1),
  case_id          uuid NOT NULL REFERENCES cases(id),
  status           text NOT NULL DEFAULT 'draft'
                   CHECK (status IN ('draft','in_review','approved','issued','superseded','withdrawn')),
  title            text NOT NULL,
  content          jsonb NOT NULL DEFAULT '{}'::jsonb,   -- examiner-written sections
  author_id        uuid NOT NULL REFERENCES users(id),
  reviewer_id      uuid REFERENCES users(id),
  submitted_at     timestamptz,
  reviewed_at      timestamptz,
  review_comments  text,
  issued_by        uuid REFERENCES users(id),
  issued_at        timestamptz,
  snapshot         jsonb,                          -- frozen system facts at issue time
  pdf_sha256       char(64),
  pdf_size         bigint,
  storage_uri      text,
  supersedes_id    uuid REFERENCES court_reports(id),
  amendment_reason text,
  withdrawn_reason text,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  UNIQUE (report_number, version),
  CHECK (status NOT IN ('issued','superseded') OR (pdf_sha256 IS NOT NULL AND storage_uri IS NOT NULL AND issued_at IS NOT NULL))
);
CREATE UNIQUE INDEX court_one_open_version ON court_reports(report_number)
  WHERE status IN ('draft','in_review','approved');

-- 17. court_report_events (APPEND-ONLY signature & workflow log) --------
CREATE TABLE court_report_events (
  id            bigserial PRIMARY KEY,
  report_id     uuid NOT NULL REFERENCES court_reports(id),
  action        text NOT NULL,      -- created, edited, submitted, approved, returned, issued, amended, superseded, withdrawn
  user_id       uuid REFERENCES users(id),
  badge_number  text,
  role          text,
  pin_verified  boolean NOT NULL DEFAULT false,
  comment       text NOT NULL DEFAULT '',
  pdf_sha256    char(64),
  at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX cre_report_idx ON court_report_events(report_id, id);

-- =====================================================================
-- Functions & triggers
-- =====================================================================

-- Case numbers: CYB-<year>-NNNN
CREATE FUNCTION next_case_number() RETURNS text LANGUAGE sql AS $$
  SELECT 'CYB-' || to_char(now() AT TIME ZONE 'UTC', 'YYYY') || '-' || lpad(nextval('cims.case_number_seq')::text, 4, '0');
$$;

-- Generic append-only guard -------------------------------------------
CREATE FUNCTION forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'APPEND_ONLY: % on % is forbidden — records are immutable', TG_OP, TG_TABLE_NAME
    USING ERRCODE = 'insufficient_privilege';
END $$;

CREATE TRIGGER coc_no_update   BEFORE UPDATE OR DELETE ON chain_of_custody  FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER coc_no_truncate BEFORE TRUNCATE         ON chain_of_custody  FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER owl_no_update   BEFORE UPDATE OR DELETE ON officer_work_logs FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER owl_no_truncate BEFORE TRUNCATE         ON officer_work_logs FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER aud_no_update   BEFORE UPDATE OR DELETE ON audit_log         FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER aud_no_truncate BEFORE TRUNCATE         ON audit_log         FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER evf_no_update   BEFORE UPDATE OR DELETE ON evidence_files    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- Assignment history: never delete; only close an open row once ---------
CREATE FUNCTION guard_assignment_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'APPEND_ONLY: assignment history cannot be deleted' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF OLD.ended_at IS NOT NULL
     OR NEW.case_id <> OLD.case_id OR NEW.user_id <> OLD.user_id OR NEW.assignment <> OLD.assignment
     OR NEW.assigned_by <> OLD.assigned_by OR NEW.assigned_at <> OLD.assigned_at OR NEW.reason <> OLD.reason THEN
    RAISE EXCEPTION 'APPEND_ONLY: only ended_at/ended_by/end_reason may be set, once' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER ca_history BEFORE UPDATE OR DELETE ON case_assignments FOR EACH ROW EXECUTE FUNCTION guard_assignment_history();

-- Canonical payload for a custody row (hashed with SHA-256) -------------
CREATE FUNCTION coc_payload(r chain_of_custody) RETURNS text LANGUAGE sql STABLE AS $$
  SELECT concat_ws('|',
    r.id::text, r.exhibit_id::text, r.action,
    coalesce(r.from_user_id::text,''), coalesce(r.to_user_id::text,''),
    r.location, r.notes, r.releasing_pin_ok::text, r.receiving_pin_ok::text,
    r.recorded_by::text,
    to_char(r.event_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    r.prev_row_hash);
$$;

CREATE FUNCTION coc_hash_chain() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE prev text;
BEGIN
  -- serialise appends per exhibit so two concurrent handoffs can't fork the chain
  PERFORM pg_advisory_xact_lock(hashtext('coc:' || NEW.exhibit_id::text));
  SELECT row_hash INTO prev FROM cims.chain_of_custody
   WHERE exhibit_id = NEW.exhibit_id ORDER BY id DESC LIMIT 1;
  NEW.prev_row_hash := coalesce(prev, repeat('0', 64));
  NEW.event_at := date_trunc('microseconds', coalesce(NEW.event_at, now()));
  NEW.row_hash := encode(public.digest(cims.coc_payload(NEW), 'sha256'), 'hex');
  RETURN NEW;
END $$;
CREATE TRIGGER coc_chain BEFORE INSERT ON chain_of_custody FOR EACH ROW EXECUTE FUNCTION coc_hash_chain();

-- Verification view: recomputes every link and every hash -----------------
CREATE VIEW coc_verification AS
SELECT c.id, c.exhibit_id, c.event_at, c.prev_row_hash, c.row_hash,
       encode(public.digest(cims.coc_payload(c), 'sha256'), 'hex') AS recomputed_hash,
       c.prev_row_hash = coalesce(lag(c.row_hash) OVER w, repeat('0', 64)) AS link_ok,
       c.row_hash = encode(public.digest(cims.coc_payload(c), 'sha256'), 'hex') AS hash_ok
FROM chain_of_custody c
WINDOW w AS (PARTITION BY c.exhibit_id ORDER BY c.id);

-- Clause 6.2 helper: does a user hold a valid cert for a discipline? -----
CREATE FUNCTION has_valid_cert(p_user uuid, p_disc discipline) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM cims.certifications
                  WHERE user_id = p_user AND discipline = p_disc AND expires_on >= current_date);
$$;

-- Clause 6.2: examiners may only be assigned to cases they are competent for
CREATE FUNCTION gate_assignment_competence() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r lab_role; d discipline; nm text;
BEGIN
  SELECT role, full_name INTO r, nm FROM cims.users WHERE id = NEW.user_id;
  SELECT discipline INTO d FROM cims.cases WHERE id = NEW.case_id;
  IF r = 'DES' AND NOT cims.has_valid_cert(NEW.user_id, d) THEN
    RAISE EXCEPTION 'ISO17025_6_2: % has no valid % forensics certification — assignment blocked (Clause 6.2 personnel competence)', nm, d
      USING ERRCODE = 'check_violation';
  END IF;
  IF r NOT IN ('DES','DEFR','LAB_MANAGER') THEN
    RAISE EXCEPTION 'RBAC: role % cannot be assigned as a case officer', r USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER ca_competence BEFORE INSERT ON case_assignments FOR EACH ROW EXECUTE FUNCTION gate_assignment_competence();

-- Work logs: stamp badge, enforce 6.2 + 6.4/6.5 + review lock ------------
CREATE FUNCTION gate_work_log() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE u record; c record; e record;
BEGIN
  SELECT role, badge_number, full_name INTO u FROM cims.users WHERE id = NEW.user_id;
  SELECT status, discipline, case_number INTO c FROM cims.cases WHERE id = NEW.case_id;
  NEW.badge_number := u.badge_number;                        -- authoritative stamp
  NEW.created_at   := coalesce(NEW.created_at, now());

  IF c.status IN ('Peer Review','Completed','Released') AND NEW.entry_type <> 'status_note' THEN
    RAISE EXCEPTION 'CASE_LOCKED: % is in status "%" — examination records are locked', c.case_number, c.status
      USING ERRCODE = 'check_violation';
  END IF;

  IF NEW.entry_type IN ('acquisition','exam_note') AND u.role = 'DES'
     AND NOT cims.has_valid_cert(NEW.user_id, c.discipline) THEN
    RAISE EXCEPTION 'ISO17025_6_2: % has no valid % forensics certification — examination logging blocked (Clause 6.2)', u.full_name, c.discipline
      USING ERRCODE = 'check_violation';
  END IF;

  IF NEW.entry_type = 'acquisition' THEN
    IF NEW.equipment_id IS NULL THEN
      RAISE EXCEPTION 'ISO17025_6_4: a calibrated write-blocker / acquisition tool must be selected for a digital acquisition'
        USING ERRCODE = 'check_violation';
    END IF;
    SELECT asset_tag, calibration_due, status INTO e FROM cims.lab_equipment WHERE id = NEW.equipment_id;
    IF e.calibration_due < current_date OR e.status <> 'in_service' THEN
      RAISE EXCEPTION 'ISO17025_6_4: equipment % calibration expired on % — select a valid, calibrated tool (Clauses 6.4/6.5)', e.asset_tag, e.calibration_due
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER owl_gate BEFORE INSERT ON officer_work_logs FOR EACH ROW EXECUTE FUNCTION gate_work_log();

-- Peer review impartiality: reviewer may never have worked the case -------
CREATE FUNCTION gate_peer_review() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE nm text;
BEGIN
  IF EXISTS (SELECT 1 FROM cims.case_assignments WHERE case_id = NEW.case_id AND user_id = NEW.reviewer_id)
     OR EXISTS (SELECT 1 FROM cims.officer_work_logs WHERE case_id = NEW.case_id AND user_id = NEW.reviewer_id) THEN
    SELECT full_name INTO nm FROM cims.users WHERE id = NEW.reviewer_id;
    RAISE EXCEPTION 'ISO17025_IMPARTIALITY: % worked on this case and cannot review it (Clause 4.1 / 7.8)', nm
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER pr_impartial BEFORE INSERT OR UPDATE OF reviewer_id ON peer_reviews FOR EACH ROW EXECUTE FUNCTION gate_peer_review();

-- Case closure gates: open NCW blocks closure; review must be complete ----
CREATE FUNCTION gate_case_status() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE n int; lead uuid; nm text;
BEGIN
  NEW.updated_at := now();
  IF NEW.status = OLD.status THEN RETURN NEW; END IF;

  IF NEW.status IN ('Completed','Released') THEN
    SELECT count(*) INTO n FROM cims.nonconforming_work WHERE case_id = NEW.id AND status = 'open';
    IF n > 0 THEN
      RAISE EXCEPTION 'ISO17025_7_10: case % has % open nonconforming work record(s) — closure blocked until the Lab Manager resolves them (Clauses 7.9–7.11)', NEW.case_number, n
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  IF NEW.status = 'Completed' AND OLD.status <> 'Released' THEN
    IF (SELECT count(DISTINCT stage) FROM cims.peer_reviews
         WHERE case_id = NEW.id AND decision = 'approved') < 2 THEN
      RAISE EXCEPTION 'REVIEW_INCOMPLETE: % needs approved Technical AND Administrative reviews before completion', NEW.case_number
        USING ERRCODE = 'check_violation';
    END IF;
    NEW.closed_at := now();
  END IF;

  IF NEW.status = 'Peer Review' THEN
    SELECT user_id INTO lead FROM cims.case_assignments
     WHERE case_id = NEW.id AND assignment = 'lead' AND ended_at IS NULL;
    IF lead IS NOT NULL AND (SELECT role FROM cims.users WHERE id = lead) = 'DES'
       AND NOT cims.has_valid_cert(lead, NEW.discipline) THEN
      SELECT full_name INTO nm FROM cims.users WHERE id = lead;
      RAISE EXCEPTION 'ISO17025_6_2: lead examiner % has no valid % certification — report submission blocked (Clause 6.2)', nm, NEW.discipline
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER cases_gate BEFORE UPDATE ON cases FOR EACH ROW EXECUTE FUNCTION gate_case_status();

-- Request numbers: REQ-<year>-NNNN
CREATE FUNCTION next_request_number() RETURNS text LANGUAGE sql AS $$
  SELECT 'REQ-' || to_char(now() AT TIME ZONE 'UTC', 'YYYY') || '-' || lpad(nextval('cims.request_number_seq')::text, 4, '0');
$$;

-- Request lifecycle: submitted -> triaged -> accepted/rejected -> converted.
-- Rejected and converted are terminal; a converted request must name its case.
CREATE FUNCTION gate_request_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF OLD.case_id IS NOT NULL AND NEW.case_id IS DISTINCT FROM OLD.case_id THEN
    RAISE EXCEPTION 'REQUEST_STATE: % is already linked to a case', OLD.request_number USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = OLD.status THEN RETURN NEW; END IF;
  IF OLD.status IN ('rejected','converted') THEN
    RAISE EXCEPTION 'REQUEST_CLOSED: % is already %', OLD.request_number, OLD.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'submitted' OR (NEW.status = 'triaged' AND OLD.status <> 'submitted') THEN
    RAISE EXCEPTION 'REQUEST_STATE: % cannot move from % back to %', OLD.request_number, OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'rejected' AND coalesce(btrim(NEW.decision_reason), '') = '' THEN
    RAISE EXCEPTION 'REQUEST_STATE: a reason is required to reject %', OLD.request_number USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'converted' AND NEW.case_id IS NULL THEN
    RAISE EXCEPTION 'REQUEST_STATE: % cannot be marked converted without a case', OLD.request_number USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER sr_gate BEFORE UPDATE ON service_requests FOR EACH ROW EXECUTE FUNCTION gate_request_status();
CREATE TRIGGER sr_no_delete BEFORE DELETE ON service_requests FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER ri_no_delete BEFORE DELETE ON request_items    FOR EACH ROW EXECUTE FUNCTION forbid_mutation();

-- Court reports: append-only event log ---------------------------------
CREATE TRIGGER cre_no_update   BEFORE UPDATE OR DELETE ON court_report_events FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER cre_no_truncate BEFORE TRUNCATE         ON court_report_events FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();

-- 18. exhibit_tasks (dividing the work on a case between its officers) ----
CREATE TABLE exhibit_tasks (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id       uuid NOT NULL REFERENCES cases(id),
  exhibit_id    uuid REFERENCES exhibits(id),
  assigned_to   uuid NOT NULL REFERENCES users(id),
  title         text NOT NULL CHECK (length(btrim(title)) >= 3),
  status        text NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','in_progress','blocked','done')),
  note          text NOT NULL DEFAULT '',
  created_by    uuid NOT NULL REFERENCES users(id),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  completed_at  timestamptz
);
CREATE INDEX et_case_idx ON exhibit_tasks(case_id, created_at);

-- 19. case_messages (APPEND-ONLY team thread: notes, handovers, @mentions) --
CREATE TABLE case_messages (
  id            bigserial PRIMARY KEY,
  case_id       uuid NOT NULL REFERENCES cases(id),
  user_id       uuid NOT NULL REFERENCES users(id),
  badge_number  text NOT NULL,
  kind          text NOT NULL DEFAULT 'note' CHECK (kind IN ('note','handover','question')),
  body          text NOT NULL CHECK (length(btrim(body)) >= 2),
  mentions      uuid[] NOT NULL DEFAULT '{}',
  exhibit_id    uuid REFERENCES exhibits(id),
  created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX cm_case_idx ON case_messages(case_id, id);
CREATE TRIGGER cm_no_update   BEFORE UPDATE OR DELETE ON case_messages FOR EACH ROW EXECUTE FUNCTION forbid_mutation();
CREATE TRIGGER cm_no_truncate BEFORE TRUNCATE         ON case_messages FOR EACH STATEMENT EXECUTE FUNCTION forbid_mutation();

-- A task can only go to an officer currently on the case; examination work still needs competence (Clause 6.2)
CREATE FUNCTION gate_exhibit_task() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c record; u record;
BEGIN
  SELECT status, discipline, case_number INTO c FROM cims.cases WHERE id = NEW.case_id;
  IF TG_OP = 'INSERT' OR NEW.assigned_to IS DISTINCT FROM OLD.assigned_to THEN
    IF NOT EXISTS (SELECT 1 FROM cims.case_assignments WHERE case_id = NEW.case_id AND user_id = NEW.assigned_to AND ended_at IS NULL) THEN
      SELECT full_name INTO u FROM cims.users WHERE id = NEW.assigned_to;
      RAISE EXCEPTION 'TEAM: % is not on the % case team — add them as an officer first', u.full_name, c.case_number
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.exhibit_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM cims.exhibits WHERE id = NEW.exhibit_id AND case_id = NEW.case_id) THEN
    RAISE EXCEPTION 'TEAM: that exhibit does not belong to %', c.case_number USING ERRCODE = 'check_violation';
  END IF;
  IF c.status IN ('Completed','Released') AND (TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status) THEN
    RAISE EXCEPTION 'CASE_LOCKED: % is %; its task board is closed', c.case_number, c.status USING ERRCODE = 'check_violation';
  END IF;
  NEW.updated_at := now();
  NEW.completed_at := CASE WHEN NEW.status = 'done' THEN coalesce(NEW.completed_at, now()) ELSE NULL END;
  RETURN NEW;
END $$;
CREATE TRIGGER et_gate BEFORE INSERT OR UPDATE ON exhibit_tasks FOR EACH ROW EXECUTE FUNCTION gate_exhibit_task();

-- Court reports: lifecycle + ISO gates -----------------------------------
CREATE FUNCTION gate_court_report() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c record; u record; n int; bad_chains int;
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'APPEND_ONLY: court reports are never deleted (withdraw or supersede instead)'
      USING ERRCODE = 'insufficient_privilege';
  END IF;

  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'draft' THEN
      RAISE EXCEPTION 'COURT_WORKFLOW: a court report must start as a draft' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;

  -- Issued / superseded / withdrawn documents are frozen
  IF OLD.status IN ('issued','superseded','withdrawn') THEN
    IF NEW.content IS DISTINCT FROM OLD.content OR NEW.snapshot IS DISTINCT FROM OLD.snapshot
       OR NEW.pdf_sha256 IS DISTINCT FROM OLD.pdf_sha256 OR NEW.storage_uri IS DISTINCT FROM OLD.storage_uri
       OR NEW.issued_at IS DISTINCT FROM OLD.issued_at OR NEW.issued_by IS DISTINCT FROM OLD.issued_by
       OR NEW.author_id IS DISTINCT FROM OLD.author_id OR NEW.reviewer_id IS DISTINCT FROM OLD.reviewer_id
       OR NEW.title IS DISTINCT FROM OLD.title OR NEW.case_id IS DISTINCT FROM OLD.case_id THEN
      RAISE EXCEPTION 'APPEND_ONLY: % court report % v% is frozen — issue an amended version instead', OLD.status, OLD.report_number, OLD.version
        USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF NOT (OLD.status = 'issued' AND NEW.status IN ('issued','superseded','withdrawn')) AND NEW.status <> OLD.status THEN
      RAISE EXCEPTION 'COURT_WORKFLOW: % report cannot move to %', OLD.status, NEW.status USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
  END IF;

  -- Content may only change while drafting
  IF NEW.content IS DISTINCT FROM OLD.content AND OLD.status <> 'draft' THEN
    RAISE EXCEPTION 'COURT_WORKFLOW: report content is locked once submitted for review' USING ERRCODE = 'check_violation';
  END IF;

  NEW.updated_at := now();
  IF NEW.status = OLD.status THEN RETURN NEW; END IF;

  SELECT * INTO c FROM cims.cases WHERE id = NEW.case_id;

  -- Allowed transitions
  IF NOT ((OLD.status = 'draft' AND NEW.status IN ('in_review','withdrawn'))
       OR (OLD.status = 'in_review' AND NEW.status IN ('approved','draft'))
       OR (OLD.status = 'approved' AND NEW.status IN ('issued','draft'))) THEN
    RAISE EXCEPTION 'COURT_WORKFLOW: % → % is not a permitted transition', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;

  IF NEW.status = 'in_review' THEN
    SELECT role, full_name INTO u FROM cims.users WHERE id = NEW.author_id;
    IF u.role = 'DES' AND NOT cims.has_valid_cert(NEW.author_id, c.discipline) THEN
      RAISE EXCEPTION 'ISO17025_6_2: % has no valid % forensics certification — cannot sign a court report (Clause 6.2)', u.full_name, c.discipline
        USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reviewer_id IS NULL OR NEW.reviewer_id = NEW.author_id THEN
      RAISE EXCEPTION 'ISO17025_IMPARTIALITY: an independent technical reviewer (not the author) is required' USING ERRCODE = 'check_violation';
    END IF;
    IF EXISTS (SELECT 1 FROM cims.case_assignments WHERE case_id = NEW.case_id AND user_id = NEW.reviewer_id)
       OR EXISTS (SELECT 1 FROM cims.officer_work_logs WHERE case_id = NEW.case_id AND user_id = NEW.reviewer_id) THEN
      SELECT full_name INTO u FROM cims.users WHERE id = NEW.reviewer_id;
      RAISE EXCEPTION 'ISO17025_IMPARTIALITY: % worked on this case and cannot technically review its court report', u.full_name
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  IF NEW.status IN ('approved','issued') THEN
    SELECT count(*) INTO n FROM cims.nonconforming_work WHERE case_id = NEW.case_id AND status = 'open';
    IF n > 0 THEN
      RAISE EXCEPTION 'ISO17025_7_10: case % has % open nonconforming work record(s) — the report cannot be approved or issued', c.case_number, n
        USING ERRCODE = 'check_violation';
    END IF;
    SELECT count(DISTINCT v.exhibit_id) INTO bad_chains FROM cims.coc_verification v
      JOIN cims.exhibits e ON e.id = v.exhibit_id WHERE e.case_id = NEW.case_id AND NOT (v.link_ok AND v.hash_ok);
    IF bad_chains > 0 THEN
      RAISE EXCEPTION 'CUSTODY_INTEGRITY: % exhibit custody chain(s) on % fail SHA-256 verification — report cannot be issued', bad_chains, c.case_number
        USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  IF NEW.status = 'issued' AND (NEW.pdf_sha256 IS NULL OR NEW.storage_uri IS NULL OR NEW.snapshot IS NULL) THEN
    RAISE EXCEPTION 'COURT_WORKFLOW: issuing requires the frozen PDF, its SHA-256 and the evidence snapshot' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER court_gate BEFORE INSERT OR UPDATE OR DELETE ON court_reports FOR EACH ROW EXECUTE FUNCTION gate_court_report();

CREATE FUNCTION next_court_report_number() RETURNS text LANGUAGE sql AS $$
  SELECT 'GPS-CCU-CR-' || to_char(now() AT TIME ZONE 'UTC', 'YYYY') || '-' || lpad(nextval('cims.court_report_seq')::text, 4, '0');
$$;

-- Pin search_path on every function so gates resolve identically for any caller
DO $$
DECLARE f record;
BEGIN
  FOR f IN SELECT p.oid::regprocedure AS sig FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'cims' LOOP
    EXECUTE format('ALTER FUNCTION %s SET search_path = cims, public', f.sig);
  END LOOP;
END $$;

-- =====================================================================
-- Least-privilege grants for the application role
-- =====================================================================
GRANT USAGE ON SCHEMA cims TO cims_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA cims TO cims_app;
GRANT SELECT ON coc_verification TO cims_app;
GRANT UPDATE ON cases, case_assignments, exhibits, lab_equipment, certifications,
                peer_reviews, nonconforming_work, users, service_requests, request_items, court_reports, exhibit_tasks TO cims_app;
GRANT DELETE ON case_entities TO cims_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA cims TO cims_app;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA cims TO cims_app;

-- Explicitly revoke mutation of the evidentiary record (TC-06)
REVOKE UPDATE, DELETE, TRUNCATE ON chain_of_custody, officer_work_logs, audit_log, evidence_files, court_report_events, case_messages FROM cims_app;
REVOKE DELETE, TRUNCATE ON court_reports FROM cims_app;
REVOKE UPDATE, DELETE, TRUNCATE ON chain_of_custody, officer_work_logs, audit_log, evidence_files, court_report_events FROM PUBLIC;
