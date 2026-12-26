DROP POLICY IF EXISTS p_audit_insert ON public.erp_audit_logs; CREATE POLICY p_audit_insert ON public.erp_audit_logs FOR INSERT TO eduportal_app WITH CHECK (true);

ALTER TABLE public.erp_documents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_documents; CREATE POLICY p_office_ops ON public.erp_documents FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_exam_duties ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_duties; CREATE POLICY p_academic_scoped ON public.erp_exam_duties FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_routine_versions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_routine_versions; CREATE POLICY p_academic_scoped ON public.erp_exam_routine_versions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_seating_versions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_seating_versions; CREATE POLICY p_academic_scoped ON public.erp_exam_seating_versions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_subjects ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_subjects; CREATE POLICY p_academic_scoped ON public.erp_exam_subjects FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_finance_transactions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_finance_transactions; CREATE POLICY p_office_ops ON public.erp_finance_transactions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_guardians ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_guardians; CREATE POLICY p_student_scoped ON public.erp_guardians FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_gunotsav_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_gunotsav_items; CREATE POLICY p_office_ops ON public.erp_gunotsav_items FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_homework_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_homework_items; CREATE POLICY p_staff_scoped ON public.erp_homework_items FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (teacher_id = (SELECT private.ctx_teacher_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (teacher_id = (SELECT private.ctx_teacher_id())));

ALTER TABLE public.erp_lesson_plans ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_lesson_plans; CREATE POLICY p_staff_scoped ON public.erp_lesson_plans FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (teacher_id = (SELECT private.ctx_teacher_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (teacher_id = (SELECT private.ctx_teacher_id())));

ALTER TABLE public.erp_login_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_audit_read ON public.erp_login_history; CREATE POLICY p_audit_read ON public.erp_login_history FOR SELECT TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'academic');

DROP POLICY IF EXISTS p_audit_insert ON public.erp_login_history; CREATE POLICY p_audit_insert ON public.erp_login_history FOR INSERT TO eduportal_app WITH CHECK (true);

ALTER TABLE public.erp_pm_purchase_list_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_purchase_list_items; CREATE POLICY p_pm_poshan_access ON public.erp_pm_purchase_list_items FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_stock_ledger ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_stock_ledger; CREATE POLICY p_pm_poshan_access ON public.erp_pm_stock_ledger FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_smdc_meetings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_smdc_meetings; CREATE POLICY p_office_ops ON public.erp_smdc_meetings FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_syllabus_plans ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_syllabus_plans; CREATE POLICY p_staff_scoped ON public.erp_syllabus_plans FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (teacher_id = (SELECT private.ctx_teacher_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (teacher_id = (SELECT private.ctx_teacher_id())));

ALTER TABLE public.erp_teacher_notifications_read ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_teacher_notifications_read; CREATE POLICY p_staff_scoped ON public.erp_teacher_notifications_read FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (user_id = (SELECT private.ctx_user_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (user_id = (SELECT private.ctx_user_id())));

ALTER TABLE public.erp_teacher_preferences ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_teacher_preferences; CREATE POLICY p_staff_scoped ON public.erp_teacher_preferences FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (user_id = (SELECT private.ctx_user_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (user_id = (SELECT private.ctx_user_id())));

ALTER TABLE public.erp_timetable_notifications ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_timetable_notifications; CREATE POLICY p_academic_scoped ON public.erp_timetable_notifications FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_timetable_substitutions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_timetable_substitutions; CREATE POLICY p_academic_scoped ON public.erp_timetable_substitutions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_user_mfa ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.erp_user_mfa; CREATE POLICY p_auth_internal ON public.erp_user_mfa FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.erp_user_specialized_roles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.erp_user_specialized_roles; CREATE POLICY p_auth_internal ON public.erp_user_specialized_roles FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.game_scores ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.game_scores; CREATE POLICY p_erp_default ON public.game_scores FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));

ALTER TABLE public.hs_elective_groups ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_elective_groups; CREATE POLICY p_academic_scoped ON public.hs_elective_groups FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_generations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_generations; CREATE POLICY p_academic_scoped ON public.hs_generations FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_rooms ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_rooms; CREATE POLICY p_academic_scoped ON public.hs_rooms FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.ix_chapters ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.ix_chapters; CREATE POLICY p_academic_scoped ON public.ix_chapters FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.ix_students ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.ix_students; CREATE POLICY p_academic_scoped ON public.ix_students FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.ix_unit_tests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.ix_unit_tests; CREATE POLICY p_academic_scoped ON public.ix_unit_tests FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.password_resets ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.password_resets; CREATE POLICY p_auth_internal ON public.password_resets FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.sessions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_auth_internal ON public.sessions; CREATE POLICY p_auth_internal ON public.sessions FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) IN ('anon','super_admin','principal','office','academic','teacher','pm_poshan','librarian','student','parent','auditor'));

ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.students; CREATE POLICY p_student_scoped ON public.students FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_substitutions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_substitutions; CREATE POLICY p_academic_scoped ON public.v2_substitutions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_versions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_versions; CREATE POLICY p_academic_scoped ON public.v2_versions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_announcement_reads ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_announcement_reads; CREATE POLICY p_office_ops ON public.erp_announcement_reads FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_classroom_activities ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_classroom_activities; CREATE POLICY p_staff_scoped ON public.erp_classroom_activities FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (teacher_id = (SELECT private.ctx_teacher_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (teacher_id = (SELECT private.ctx_teacher_id())));

ALTER TABLE public.erp_comm_dispatch_log ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_comm_dispatch_log; CREATE POLICY p_office_ops ON public.erp_comm_dispatch_log FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_digital_archive_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_digital_archive_items; CREATE POLICY p_office_ops ON public.erp_digital_archive_items FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_learning_materials ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.erp_learning_materials; CREATE POLICY p_erp_default ON public.erp_learning_materials FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));

ALTER TABLE public.erp_pm_fund_ledger ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_fund_ledger; CREATE POLICY p_pm_poshan_access ON public.erp_pm_fund_ledger FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_stock_adjustments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_stock_adjustments; CREATE POLICY p_pm_poshan_access ON public.erp_pm_stock_adjustments FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_pm_stock_receipts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_pm_poshan_access ON public.erp_pm_stock_receipts; CREATE POLICY p_pm_poshan_access ON public.erp_pm_stock_receipts FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor())) WITH CHECK ((SELECT private.has_office_role('pm_poshan')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_smdc_members_attendance ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_smdc_members_attendance; CREATE POLICY p_office_ops ON public.erp_smdc_members_attendance FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_smdc_resolutions ENABLE ROW LEVEL SECURITY;
