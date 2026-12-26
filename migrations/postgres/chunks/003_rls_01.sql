DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'eduportal_app') THEN
    CREATE ROLE eduportal_app NOLOGIN NOINHERIT NOBYPASSRLS;
  END IF;
END $$;

GRANT eduportal_app TO postgres;

CREATE OR REPLACE FUNCTION private.prevent_audit_log_mutation()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Audit logs are immutable: deletion is forbidden.' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF TG_OP = 'UPDATE' THEN
    IF NOT (
      NEW.actor_user_id IS NULL AND OLD.actor_user_id IS NOT NULL
      AND NEW.id = OLD.id
      AND NEW.actor_username IS NOT DISTINCT FROM OLD.actor_username
      AND NEW.actor_role IS NOT DISTINCT FROM OLD.actor_role
      AND NEW.module_code IS NOT DISTINCT FROM OLD.module_code
      AND NEW.action IS NOT DISTINCT FROM OLD.action
      AND NEW.entity_type IS NOT DISTINCT FROM OLD.entity_type
      AND NEW.entity_id IS NOT DISTINCT FROM OLD.entity_id
      AND NEW.summary IS NOT DISTINCT FROM OLD.summary
      AND NEW.before_json IS NOT DISTINCT FROM OLD.before_json
      AND NEW.after_json IS NOT DISTINCT FROM OLD.after_json
      AND NEW.reason IS NOT DISTINCT FROM OLD.reason
      AND NEW.ip_address IS NOT DISTINCT FROM OLD.ip_address
      AND NEW.status IS NOT DISTINCT FROM OLD.status
      AND NEW.created_at IS NOT DISTINCT FROM OLD.created_at
    ) THEN
      RAISE EXCEPTION 'Audit logs are immutable: modification is forbidden.' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
  END IF;
  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION private.prevent_login_history_mutation()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'Login history is immutable: deletion is forbidden.' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF TG_OP = 'UPDATE' THEN
    IF NOT (
      NEW.user_id IS NULL AND OLD.user_id IS NOT NULL
      AND NEW.id = OLD.id
      AND NEW.username IS NOT DISTINCT FROM OLD.username
      AND NEW.role IS NOT DISTINCT FROM OLD.role
      AND NEW.event_type IS NOT DISTINCT FROM OLD.event_type
      AND NEW.ip_address IS NOT DISTINCT FROM OLD.ip_address
      AND NEW.user_agent IS NOT DISTINCT FROM OLD.user_agent
      AND NEW.detail IS NOT DISTINCT FROM OLD.detail
      AND NEW.created_at IS NOT DISTINCT FROM OLD.created_at
    ) THEN
      RAISE EXCEPTION 'Login history is immutable: modification is forbidden.' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
  END IF;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_erp_audit_logs_immutable ON public.erp_audit_logs;

CREATE TRIGGER trg_erp_audit_logs_immutable BEFORE UPDATE OR DELETE ON public.erp_audit_logs FOR EACH ROW EXECUTE FUNCTION private.prevent_audit_log_mutation();

DROP TRIGGER IF EXISTS trg_erp_login_history_immutable ON public.erp_login_history;

CREATE TRIGGER trg_erp_login_history_immutable BEFORE UPDATE OR DELETE ON public.erp_login_history FOR EACH ROW EXECUTE FUNCTION private.prevent_login_history_mutation();

CREATE OR REPLACE FUNCTION private.ctx_user_id() RETURNS bigint LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT NULLIF(current_setting('app.current_user_id', true), '')::bigint; $$;

CREATE OR REPLACE FUNCTION private.ctx_role() RETURNS text LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT COALESCE(NULLIF(current_setting('app.current_role', true), ''), 'anon'); $$;

CREATE OR REPLACE FUNCTION private.ctx_teacher_id() RETURNS bigint LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT NULLIF(current_setting('app.current_teacher_id', true), '')::bigint; $$;

CREATE OR REPLACE FUNCTION private.ctx_student_id() RETURNS bigint LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT NULLIF(current_setting('app.current_student_id', true), '')::bigint; $$;

CREATE OR REPLACE FUNCTION private.ctx_office_roles() RETURNS text[] LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT string_to_array(COALESCE(current_setting('app.office_roles', true), ''), ','); $$;

CREATE OR REPLACE FUNCTION private.is_admin() RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT private.ctx_role() IN ('super_admin', 'principal') OR 'super_admin' = ANY(private.ctx_office_roles()); $$;

CREATE OR REPLACE FUNCTION private.is_academic_or_admin() RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT private.is_admin() OR private.ctx_role() = 'academic'; $$;

CREATE OR REPLACE FUNCTION private.is_auditor() RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT private.ctx_role() = 'auditor' OR 'auditor' = ANY(private.ctx_office_roles()); $$;

CREATE OR REPLACE FUNCTION private.has_office_role(req_role text) RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$ SELECT private.is_admin() OR private.ctx_role() = req_role OR req_role = ANY(private.ctx_office_roles()); $$;

CREATE OR REPLACE FUNCTION private.resolve_session_user(p_token_hash text)
RETURNS TABLE (user_id bigint, username text, role text, full_name text, teacher_id bigint, active bigint, wing text, expires_at bigint)
LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
  SELECT u.id, u.username::text, u.role, u.full_name, u.teacher_id, u.active, u.wing, s.expires_at
  FROM public.sessions s
  JOIN public.users u ON u.id = s.user_id
  WHERE s.token_hash = p_token_hash AND u.active = 1;
$$;

REVOKE ALL ON FUNCTION private.resolve_session_user(text) FROM PUBLIC, anon, authenticated;

GRANT USAGE ON SCHEMA private TO eduportal_app, postgres;

GRANT EXECUTE ON FUNCTION private.ctx_user_id(), private.ctx_role(), private.ctx_teacher_id(), private.ctx_student_id(), private.ctx_office_roles(), private.is_admin(), private.is_academic_or_admin(), private.is_auditor(), private.has_office_role(text), private.resolve_session_user(text) TO eduportal_app, postgres;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, anon, authenticated;

GRANT USAGE ON SCHEMA public, extensions TO eduportal_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO eduportal_app;

REVOKE UPDATE, DELETE ON public.erp_audit_logs, public.erp_login_history FROM eduportal_app;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO eduportal_app;

ALTER TABLE public.academic_sessions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.academic_sessions; CREATE POLICY p_meta_read ON public.academic_sessions FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.academic_sessions; CREATE POLICY p_meta_insert ON public.academic_sessions FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.academic_sessions; CREATE POLICY p_meta_update ON public.academic_sessions FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.academic_sessions; CREATE POLICY p_meta_delete ON public.academic_sessions FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.classes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.classes; CREATE POLICY p_meta_read ON public.classes FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.classes; CREATE POLICY p_meta_insert ON public.classes FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.classes; CREATE POLICY p_meta_update ON public.classes FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.classes; CREATE POLICY p_meta_delete ON public.classes FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.docusign_envelopes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.docusign_envelopes; CREATE POLICY p_office_ops ON public.docusign_envelopes FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asseb_electives ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_electives; CREATE POLICY p_academic_scoped ON public.erp_asseb_electives FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asset_categories ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_categories; CREATE POLICY p_office_ops ON public.erp_asset_categories FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asset_conditions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_conditions; CREATE POLICY p_office_ops ON public.erp_asset_conditions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asset_report_configs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_report_configs; CREATE POLICY p_office_ops ON public.erp_asset_report_configs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_document_templates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_document_templates; CREATE POLICY p_office_ops ON public.erp_document_templates FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_duty_categories ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.erp_duty_categories; CREATE POLICY p_meta_read ON public.erp_duty_categories FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.erp_duty_categories; CREATE POLICY p_meta_insert ON public.erp_duty_categories FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.erp_duty_categories; CREATE POLICY p_meta_update ON public.erp_duty_categories FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.erp_duty_categories; CREATE POLICY p_meta_delete ON public.erp_duty_categories FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.erp_exam_rooms ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_rooms; CREATE POLICY p_academic_scoped ON public.erp_exam_rooms FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_rules ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_rules; CREATE POLICY p_academic_scoped ON public.erp_exam_rules FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_inventory_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_inventory_items; CREATE POLICY p_office_ops ON public.erp_inventory_items FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_leave_types ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.erp_leave_types; CREATE POLICY p_meta_read ON public.erp_leave_types FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.erp_leave_types; CREATE POLICY p_meta_insert ON public.erp_leave_types FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.erp_leave_types; CREATE POLICY p_meta_update ON public.erp_leave_types FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.erp_leave_types; CREATE POLICY p_meta_delete ON public.erp_leave_types FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.erp_library_books ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_library_access ON public.erp_library_books; CREATE POLICY p_library_access ON public.erp_library_books FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('librarian')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student')) WITH CHECK ((SELECT private.has_office_role('librarian')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_login_throttles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.erp_login_throttles; CREATE POLICY p_auth_internal ON public.erp_login_throttles FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.erp_pm_cch_staff ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_cch_staff; CREATE POLICY p_pm_poshan_access ON public.erp_pm_cch_staff FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_config ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_config; CREATE POLICY p_pm_poshan_access ON public.erp_pm_config FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_menus ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_menus; CREATE POLICY p_pm_poshan_access ON public.erp_pm_menus FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_norms ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_norms; CREATE POLICY p_pm_poshan_access ON public.erp_pm_norms FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_principal_invitations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.erp_principal_invitations; CREATE POLICY p_auth_internal ON public.erp_principal_invitations FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.erp_reg_rate_limits ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_reg_policy ON public.erp_reg_rate_limits; CREATE POLICY p_reg_policy ON public.erp_reg_rate_limits FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'anon') WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) = 'anon');

ALTER TABLE public.erp_roles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.erp_roles; CREATE POLICY p_meta_read ON public.erp_roles FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.erp_roles; CREATE POLICY p_meta_insert ON public.erp_roles FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.erp_roles; CREATE POLICY p_meta_update ON public.erp_roles FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.erp_roles; CREATE POLICY p_meta_delete ON public.erp_roles FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.erp_shiksha_verifications ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_reg_policy ON public.erp_shiksha_verifications; CREATE POLICY p_reg_policy ON public.erp_shiksha_verifications FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'anon') WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) = 'anon');

ALTER TABLE public.erp_staff_report_configs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.erp_staff_report_configs; CREATE POLICY p_erp_default ON public.erp_staff_report_configs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));

ALTER TABLE public.erp_student_report_configs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_report_configs; CREATE POLICY p_student_scoped ON public.erp_student_report_configs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_academic_sessions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_academic_sessions; CREATE POLICY p_academic_scoped ON public.hs_academic_sessions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_audit_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_audit_logs; CREATE POLICY p_academic_scoped ON public.hs_audit_logs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_rule_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_rule_profiles; CREATE POLICY p_academic_scoped ON public.hs_rule_profiles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_rules_library ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_rules_library; CREATE POLICY p_academic_scoped ON public.hs_rules_library FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.ix_committee_checklist ENABLE ROW LEVEL SECURITY;
