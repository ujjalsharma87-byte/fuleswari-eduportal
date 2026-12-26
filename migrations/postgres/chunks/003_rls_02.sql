DROP POLICY IF EXISTS p_academic_scoped ON public.ix_committee_checklist; CREATE POLICY p_academic_scoped ON public.ix_committee_checklist FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.schema_migrations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.schema_migrations; CREATE POLICY p_meta_read ON public.schema_migrations FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.schema_migrations; CREATE POLICY p_meta_insert ON public.schema_migrations FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.schema_migrations; CREATE POLICY p_meta_update ON public.schema_migrations FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.schema_migrations; CREATE POLICY p_meta_delete ON public.schema_migrations FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.settings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.settings; CREATE POLICY p_meta_read ON public.settings FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.settings; CREATE POLICY p_meta_insert ON public.settings FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.settings; CREATE POLICY p_meta_update ON public.settings FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.settings; CREATE POLICY p_meta_delete ON public.settings FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.subjects ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.subjects; CREATE POLICY p_meta_read ON public.subjects FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.subjects; CREATE POLICY p_meta_insert ON public.subjects FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.subjects; CREATE POLICY p_meta_update ON public.subjects FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.subjects; CREATE POLICY p_meta_delete ON public.subjects FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.teachers ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.teachers; CREATE POLICY p_meta_read ON public.teachers FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.teachers; CREATE POLICY p_meta_insert ON public.teachers FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.teachers; CREATE POLICY p_meta_update ON public.teachers FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.teachers; CREATE POLICY p_meta_delete ON public.teachers FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.v2_rules ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_rules; CREATE POLICY p_academic_scoped ON public.v2_rules FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asseb_classes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_classes; CREATE POLICY p_academic_scoped ON public.erp_asseb_classes FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asseb_result_cycles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_result_cycles; CREATE POLICY p_academic_scoped ON public.erp_asseb_result_cycles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asseb_students ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_students; CREATE POLICY p_academic_scoped ON public.erp_asseb_students FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exams ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.erp_exams; CREATE POLICY p_erp_default ON public.erp_exams FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));

ALTER TABLE public.erp_finance_funds ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_finance_funds; CREATE POLICY p_office_ops ON public.erp_finance_funds FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_finance_period_locks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_finance_period_locks; CREATE POLICY p_office_ops ON public.erp_finance_period_locks FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_gunotsav_cycles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_gunotsav_cycles; CREATE POLICY p_office_ops ON public.erp_gunotsav_cycles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_office_records ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_office_records; CREATE POLICY p_office_ops ON public.erp_office_records FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_office_visitors ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_office_visitors; CREATE POLICY p_office_ops ON public.erp_office_visitors FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_official_report_submissions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_official_report_submissions; CREATE POLICY p_office_ops ON public.erp_official_report_submissions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_pm_cch_attendance ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_cch_attendance; CREATE POLICY p_pm_poshan_access ON public.erp_pm_cch_attendance FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_daily_meals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_daily_meals; CREATE POLICY p_pm_poshan_access ON public.erp_pm_daily_meals FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_foodgrain_allocations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_foodgrain_allocations; CREATE POLICY p_pm_poshan_access ON public.erp_pm_foodgrain_allocations FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_kitchen_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_kitchen_logs; CREATE POLICY p_pm_poshan_access ON public.erp_pm_kitchen_logs FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_monthly_locks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_monthly_locks; CREATE POLICY p_pm_poshan_access ON public.erp_pm_monthly_locks FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_purchase_lists ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_purchase_lists; CREATE POLICY p_pm_poshan_access ON public.erp_pm_purchase_lists FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_role_permissions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.erp_role_permissions; CREATE POLICY p_meta_read ON public.erp_role_permissions FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.erp_role_permissions; CREATE POLICY p_meta_insert ON public.erp_role_permissions FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.erp_role_permissions; CREATE POLICY p_meta_update ON public.erp_role_permissions FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.erp_role_permissions; CREATE POLICY p_meta_delete ON public.erp_role_permissions FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.erp_school_holidays ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.erp_school_holidays; CREATE POLICY p_meta_read ON public.erp_school_holidays FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.erp_school_holidays; CREATE POLICY p_meta_insert ON public.erp_school_holidays FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.erp_school_holidays; CREATE POLICY p_meta_update ON public.erp_school_holidays FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.erp_school_holidays; CREATE POLICY p_meta_delete ON public.erp_school_holidays FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.erp_stock_ledger ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_stock_ledger; CREATE POLICY p_office_ops ON public.erp_stock_ledger FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_stocktaking_cycles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_stocktaking_cycles; CREATE POLICY p_office_ops ON public.erp_stocktaking_cycles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.hs_streams ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_streams; CREATE POLICY p_academic_scoped ON public.hs_streams FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_teacher_availability ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_teacher_availability; CREATE POLICY p_academic_scoped ON public.hs_teacher_availability FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_teacher_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_teacher_profiles; CREATE POLICY p_academic_scoped ON public.hs_teacher_profiles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.sections ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_meta_read ON public.sections; CREATE POLICY p_meta_read ON public.sections FOR SELECT TO eduportal_app USING (true);

DROP POLICY IF EXISTS p_meta_insert ON public.sections; CREATE POLICY p_meta_insert ON public.sections FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_update ON public.sections; CREATE POLICY p_meta_update ON public.sections FOR UPDATE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) WITH CHECK ((SELECT private.is_academic_or_admin()));

DROP POLICY IF EXISTS p_meta_delete ON public.sections; CREATE POLICY p_meta_delete ON public.sections FOR DELETE TO eduportal_app USING ((SELECT private.is_academic_or_admin())) ;

ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_users_select ON public.users; CREATE POLICY p_users_select ON public.users FOR SELECT TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.has_office_role('office')) OR id = (SELECT private.ctx_user_id()) OR (SELECT private.ctx_role()) = 'anon');

DROP POLICY IF EXISTS p_users_insert ON public.users; CREATE POLICY p_users_insert ON public.users FOR INSERT TO eduportal_app  WITH CHECK ((SELECT private.is_admin()) OR id = (SELECT private.ctx_user_id()));

DROP POLICY IF EXISTS p_users_update ON public.users; CREATE POLICY p_users_update ON public.users FOR UPDATE TO eduportal_app USING ((SELECT private.is_admin()) OR id = (SELECT private.ctx_user_id())) WITH CHECK ((SELECT private.is_admin()) OR id = (SELECT private.ctx_user_id()));

DROP POLICY IF EXISTS p_users_delete ON public.users; CREATE POLICY p_users_delete ON public.users FOR DELETE TO eduportal_app USING ((SELECT private.is_admin()) OR id = (SELECT private.ctx_user_id())) ;

ALTER TABLE public.v2_absence_calendar ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_absence_calendar; CREATE POLICY p_academic_scoped ON public.v2_absence_calendar FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_teacher_unavailability ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_teacher_unavailability; CREATE POLICY p_academic_scoped ON public.v2_teacher_unavailability FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.assignments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.assignments; CREATE POLICY p_academic_scoped ON public.assignments FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_announcements ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_announcements; CREATE POLICY p_office_ops ON public.erp_announcements FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_approval_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_approval_requests; CREATE POLICY p_office_ops ON public.erp_approval_requests FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asseb_marks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_marks; CREATE POLICY p_academic_scoped ON public.erp_asseb_marks FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asseb_marks_audit ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_asseb_marks_audit; CREATE POLICY p_academic_scoped ON public.erp_asseb_marks_audit FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_audit_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_audit_read ON public.erp_audit_logs; CREATE POLICY p_audit_read ON public.erp_audit_logs FOR SELECT TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'academic');
