DROP POLICY IF EXISTS p_office_ops ON public.erp_smdc_resolutions; CREATE POLICY p_office_ops ON public.erp_smdc_resolutions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_staff_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_profiles; CREATE POLICY p_staff_scoped ON public.erp_staff_profiles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())));

ALTER TABLE public.erp_stock_adjustments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_stock_adjustments; CREATE POLICY p_office_ops ON public.erp_stock_adjustments FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_stock_receipts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_stock_receipts; CREATE POLICY p_office_ops ON public.erp_stock_receipts FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_student_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_profiles; CREATE POLICY p_student_scoped ON public.erp_student_profiles FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_timetable_approval_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_timetable_approval_history; CREATE POLICY p_academic_scoped ON public.erp_timetable_approval_history FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_timetable_published_slots ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_timetable_published_slots; CREATE POLICY p_academic_scoped ON public.erp_timetable_published_slots FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_hybrid_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_hybrid_history; CREATE POLICY p_academic_scoped ON public.hs_hybrid_history FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_hybrid_proposals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_hybrid_proposals; CREATE POLICY p_academic_scoped ON public.hs_hybrid_proposals FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_section_meta ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_section_meta; CREATE POLICY p_academic_scoped ON public.hs_section_meta FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_subject_assignments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_subject_assignments; CREATE POLICY p_academic_scoped ON public.hs_subject_assignments FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.ix_student_marks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.ix_student_marks; CREATE POLICY p_student_scoped ON public.ix_student_marks FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.timetable ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.timetable; CREATE POLICY p_academic_scoped ON public.timetable FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_audit_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_audit_logs; CREATE POLICY p_academic_scoped ON public.v2_audit_logs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_cells ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_cells; CREATE POLICY p_academic_scoped ON public.v2_cells FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_history; CREATE POLICY p_academic_scoped ON public.v2_history FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_mode_switch_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_mode_switch_logs; CREATE POLICY p_academic_scoped ON public.v2_mode_switch_logs FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_proposals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_proposals; CREATE POLICY p_academic_scoped ON public.v2_proposals FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.v2_snapshots ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.v2_snapshots; CREATE POLICY p_academic_scoped ON public.v2_snapshots FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asset_locations ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_locations; CREATE POLICY p_office_ops ON public.erp_asset_locations FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_certificate_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_certificate_requests; CREATE POLICY p_student_scoped ON public.erp_certificate_requests FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_digital_archive_versions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_digital_archive_versions; CREATE POLICY p_office_ops ON public.erp_digital_archive_versions FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_library_issues ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_library_access ON public.erp_library_issues; CREATE POLICY p_library_access ON public.erp_library_issues FOR ALL TO eduportal_app USING ((SELECT private.has_office_role('librarian')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_academic_or_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student')) WITH CHECK ((SELECT private.has_office_role('librarian')) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_admin()));

ALTER TABLE public.erp_parent_teacher_messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_parent_teacher_messages; CREATE POLICY p_student_scoped ON public.erp_parent_teacher_messages FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_registration_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_reg_policy ON public.erp_registration_requests; CREATE POLICY p_reg_policy ON public.erp_registration_requests FOR ALL TO eduportal_app USING ((SELECT private.is_admin()) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) = 'anon') WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.ctx_role()) = 'anon');

ALTER TABLE public.erp_school_assets ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_school_assets; CREATE POLICY p_office_ops ON public.erp_school_assets FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_staff_attendance ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_attendance; CREATE POLICY p_staff_scoped ON public.erp_staff_attendance FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))));

ALTER TABLE public.erp_staff_correction_requests ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_correction_requests; CREATE POLICY p_staff_scoped ON public.erp_staff_correction_requests FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))));

ALTER TABLE public.erp_staff_duties ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_duties; CREATE POLICY p_staff_scoped ON public.erp_staff_duties FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))));

ALTER TABLE public.erp_staff_leave_balances ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_leave_balances; CREATE POLICY p_staff_scoped ON public.erp_staff_leave_balances FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))));

ALTER TABLE public.erp_staff_leaves ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_staff_scoped ON public.erp_staff_leaves; CREATE POLICY p_staff_scoped ON public.erp_staff_leaves FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id())))) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (staff_id IN (SELECT id FROM public.erp_staff_profiles WHERE teacher_id = (SELECT private.ctx_teacher_id()) OR user_id = (SELECT private.ctx_user_id()))));

ALTER TABLE public.erp_staff_service_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_erp_default ON public.erp_staff_service_history; CREATE POLICY p_erp_default ON public.erp_staff_service_history FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_user_id()) IS NOT NULL) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')));

ALTER TABLE public.erp_stock_issues ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_stock_issues; CREATE POLICY p_office_ops ON public.erp_stock_issues FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_student_accounts ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_accounts; CREATE POLICY p_student_scoped ON public.erp_student_accounts FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_student_enrolments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_enrolments; CREATE POLICY p_student_scoped ON public.erp_student_enrolments FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_student_guardians ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_student_scoped ON public.erp_student_guardians; CREATE POLICY p_student_scoped ON public.erp_student_guardians FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.hs_generation_entries ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.hs_generation_entries; CREATE POLICY p_academic_scoped ON public.hs_generation_entries FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_asset_maintenance ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_maintenance; CREATE POLICY p_office_ops ON public.erp_asset_maintenance FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asset_movements ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_movements; CREATE POLICY p_office_ops ON public.erp_asset_movements FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_asset_stocktaking ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_office_ops ON public.erp_asset_stocktaking; CREATE POLICY p_office_ops ON public.erp_asset_stocktaking FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent','pm_poshan','librarian')) WITH CHECK ((SELECT private.is_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'academic');

ALTER TABLE public.erp_exam_marks ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_academic_scoped ON public.erp_exam_marks; CREATE POLICY p_academic_scoped ON public.erp_exam_marks FOR ALL TO eduportal_app USING ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.is_auditor()) OR (SELECT private.ctx_role()) IN ('teacher','student','parent')) WITH CHECK ((SELECT private.is_academic_or_admin()) OR (SELECT private.has_office_role('office')) OR (SELECT private.ctx_role()) = 'teacher');

ALTER TABLE public.erp_exam_report_cards ENABLE ROW LEVEL SECURITY;
