
export interface paths {
    "/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["me_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/me/tasks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["my_tasks_v1_me_tasks_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/me/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_my_settings_v1_me_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_my_settings_v1_me_settings_patch"];
        trace?: never;
    };
    "/v1/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["members_v1_members_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/members/{user_id}/job-access": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_access_v1_members__user_id__job_access_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/members/invitations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["invite_v1_members_invitations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/org": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["org_v1_org_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_jobs_v1_jobs_get"];
        put?: never;
                post: operations["create_job_v1_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_job_v1_jobs__job_id__get"];
        put?: never;
        post?: never;
                delete: operations["delete_job_v1_jobs__job_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_job_v1_jobs__job_id__patch"];
        trace?: never;
    };
    "/v1/jobs/{job_id}/ai-draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["ai_draft_v1_jobs__job_id__ai_draft_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/prepare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["prepare_v1_jobs__job_id__prepare_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/inclusive-check": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["inclusive_check_v1_jobs__job_id__inclusive_check_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/criteria/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["confirm_criteria_v1_jobs__job_id__criteria_confirm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["submit_v1_jobs__job_id__submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["approve_v1_jobs__job_id__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/request-changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["request_changes_v1_jobs__job_id__request_changes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/duplicate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["duplicate_v1_jobs__job_id__duplicate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/pause": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["pause_v1_jobs__job_id__pause_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["resume_v1_jobs__job_id__resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/close": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["close_v1_jobs__job_id__close_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/reopen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reopen_v1_jobs__job_id__reopen_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/archive": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["archive_v1_jobs__job_id__archive_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/team": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_team_v1_jobs__job_id__team_get"];
                put: operations["put_team_v1_jobs__job_id__team_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/application-form": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_form_v1_jobs__job_id__application_form_get"];
                put: operations["put_form_v1_jobs__job_id__application_form_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/rescreen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["rescreen_v1_jobs__job_id__rescreen_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/inbound-address": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["inbound_address_v1_jobs__job_id__inbound_address_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_activity_v1_jobs__job_id__activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/job-templates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_templates_v1_job_templates_get"];
        put?: never;
                post: operations["create_template_v1_job_templates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/job-templates/{template_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_template_v1_job_templates__template_id__get"];
        put?: never;
        post?: never;
                delete: operations["delete_template_v1_job_templates__template_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_template_v1_job_templates__template_id__patch"];
        trace?: never;
    };
    "/v1/departments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["departments_v1_departments_get"];
        put?: never;
                post: operations["create_department_v1_departments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/departments/{dep_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_department_v1_departments__dep_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_department_v1_departments__dep_id__patch"];
        trace?: never;
    };
    "/v1/locations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["locations_v1_locations_get"];
        put?: never;
                post: operations["create_location_v1_locations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/locations/{loc_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_location_v1_locations__loc_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_location_v1_locations__loc_id__patch"];
        trace?: never;
    };
    "/v1/channels": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["channels_v1_channels_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/companion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_companion_v1_jobs__job_id__companion_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/publications/{publication_id}/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["sync_applicants_v1_publications__publication_id__sync_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/feeds": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_feeds_v1_feeds_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/publications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_publications_v1_jobs__job_id__publications_get"];
        put?: never;
                post: operations["publish_v1_jobs__job_id__publications_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/publications/{publication_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_publication_v1_publications__publication_id__get"];
        put?: never;
        post?: never;
                delete: operations["remove_v1_publications__publication_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_publication_v1_publications__publication_id__patch"];
        trace?: never;
    };
    "/v1/publications/{publication_id}/mark-posted": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["mark_posted_v1_publications__publication_id__mark_posted_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/publications/{publication_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["retry_v1_publications__publication_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/pipeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_pipeline_v1_jobs__job_id__pipeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["compare_applications_v1_jobs__job_id__compare_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/applications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["job_applications_v1_jobs__job_id__applications_get"];
        put?: never;
                post: operations["add_application_v1_jobs__job_id__applications_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["all_applications_v1_applications_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_application_v1_applications__application_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_application_v1_applications__application_id__patch"];
        trace?: never;
    };
    "/v1/applications/{application_id}/activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["activity_v1_applications__application_id__activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/shared/{activity_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["shared_review_v1_applications__application_id__shared__activity_id__review_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["resume_v1_applications__application_id__resume_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/move": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["move_v1_applications__application_id__move_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/undo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["undo_v1_applications__application_id__undo_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reject_v1_applications__application_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/reject/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["cancel_reject_v1_applications__application_id__reject_cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/reopen": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reopen_v1_applications__application_id__reopen_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/hire": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["hire_v1_applications__application_id__hire_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/transfer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["transfer_v1_applications__application_id__transfer_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/follow": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["follow_v1_applications__application_id__follow_post"];
                delete: operations["unfollow_v1_applications__application_id__follow_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/reveal-identity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reveal_v1_applications__application_id__reveal_identity_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/bulk/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["preview_bulk_move_v1_applications_bulk_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/bulk": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["bulk_v1_applications_bulk_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/bulk-operations/{operation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["bulk_operation_v1_bulk_operations__operation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/stream": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["stream_v1_stream_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/screening": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_screening_v1_applications__application_id__screening_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/screening/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["review_screening_v1_applications__application_id__screening_review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/screening/rerun": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["rerun_v1_applications__application_id__screening_rerun_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/review-queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["review_queue_v1_review_queue_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/rejection-proposals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["rejection_proposals_v1_rejection_proposals_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/review-requests": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["review_requests_v1_review_requests_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/review-requests/{request_id}/assign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["assign_review_v1_review_requests__request_id__assign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/review-requests/{request_id}/resolve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["resolve_v1_review_requests__request_id__resolve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/notes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_notes_v1_applications__application_id__notes_get"];
        put?: never;
                post: operations["add_note_v1_applications__application_id__notes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/notes/{note_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_note_v1_notes__note_id__delete"];
        options?: never;
        head?: never;
                patch: operations["edit_note_v1_notes__note_id__patch"];
        trace?: never;
    };
    "/v1/applications/{application_id}/votes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_votes_v1_applications__application_id__votes_get"];
        put?: never;
                post: operations["vote_v1_applications__application_id__votes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/tags": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["tags_v1_tags_get"];
        put?: never;
                post: operations["create_tag_v1_tags_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_messages_v1_applications__application_id__messages_get"];
        put?: never;
                post: operations["send_v1_applications__application_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/messages/draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["draft_v1_applications__application_id__messages_draft_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/messages/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["preview_v1_messages_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/messages/{message_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["cancel_v1_messages__message_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/message-templates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["templates_v1_message_templates_get"];
        put?: never;
                post: operations["create_template_v1_message_templates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/message-templates/{template_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_template_v1_message_templates__template_id__delete"];
        options?: never;
        head?: never;
                patch: operations["update_template_v1_message_templates__template_id__patch"];
        trace?: never;
    };
    "/v1/candidates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["search_v1_candidates_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/{candidate_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_candidate_v1_candidates__candidate_id__get"];
        put?: never;
        post?: never;
                delete: operations["delete_v1_candidates__candidate_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_candidate_v1_candidates__candidate_id__patch"];
        trace?: never;
    };
    "/v1/candidates/{candidate_id}/files": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["add_file_v1_candidates__candidate_id__files_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/{candidate_id}/reparse": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reparse_v1_candidates__candidate_id__reparse_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/lookup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["lookup_v1_candidates_lookup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/duplicates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["duplicates_v1_duplicates_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/duplicates/{suggestion_id}/dismiss": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["dismiss_v1_duplicates__suggestion_id__dismiss_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/{candidate_id}/merge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["merge_v1_candidates__candidate_id__merge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/{candidate_id}/unmerge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["unmerge_v1_candidates__candidate_id__unmerge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/candidates/{candidate_id}/data-export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["data_export_v1_candidates__candidate_id__data_export_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interviews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_interviews_v1_interviews_get"];
        put?: never;
                post: operations["create_interview_v1_interviews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interviews/{interview_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_interview_v1_interviews__interview_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_interview_v1_interviews__interview_id__patch"];
        trace?: never;
    };
    "/v1/interviews/{interview_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["cancel_v1_interviews__interview_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interviews/{interview_id}/remind": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["remind_v1_interviews__interview_id__remind_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interviews/{interview_id}/no-show": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["no_show_v1_interviews__interview_id__no_show_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/availability": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["availability_v1_availability_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interviews/{interview_id}/scorecards": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["scorecards_v1_interviews__interview_id__scorecards_get"];
        put?: never;
                post: operations["submit_scorecard_v1_interviews__interview_id__scorecards_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/scorecards/{scorecard_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["edit_scorecard_v1_scorecards__scorecard_id__patch"];
        trace?: never;
    };
    "/v1/applications/{application_id}/debrief": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["debrief_v1_applications__application_id__debrief_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interview-kits": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["kits_v1_interview_kits_get"];
        put?: never;
                post: operations["put_kit_v1_interview_kits_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/interview-kits/{kit_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_kit_v1_interview_kits__kit_id__patch"];
        trace?: never;
    };
    "/v1/applications/{application_id}/offers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["create_v1_applications__application_id__offers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_offers_v1_offers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_offer_v1_offers__offer_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_offer_v1_offers__offer_id__patch"];
        trace?: never;
    };
    "/v1/offers/{offer_id}/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["preview_v1_offers__offer_id__preview_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/submit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["submit_v1_offers__offer_id__submit_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["approve_v1_offers__offer_id__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/request-changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["request_changes_v1_offers__offer_id__request_changes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/send": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["send_v1_offers__offer_id__send_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/withdraw": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["withdraw_v1_offers__offer_id__withdraw_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offers/{offer_id}/record-response": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["record_response_v1_offers__offer_id__record_response_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offer-templates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["templates_v1_offer_templates_get"];
        put?: never;
                post: operations["create_template_v1_offer_templates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/offer-templates/{template_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_template_v1_offer_templates__template_id__patch"];
        trace?: never;
    };
    "/v1/pipelines": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["pipelines_v1_pipelines_get"];
        put?: never;
                post: operations["create_pipeline_v1_pipelines_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/pipelines/{pipeline_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_pipeline_v1_pipelines__pipeline_id__get"];
                put: operations["put_pipeline_v1_pipelines__pipeline_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/rejection-reasons": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["reasons_v1_rejection_reasons_get"];
                put: operations["put_reasons_v1_rejection_reasons_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_settings_v1_settings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_settings_v1_settings_patch"];
        trace?: never;
    };
    "/v1/settings/approvers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["approver_check_v1_settings_approvers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/approvals/{approval_id}/reassign": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reassign_approval_v1_approvals__approval_id__reassign_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/saved-views": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["saved_views_v1_saved_views_get"];
        put?: never;
                post: operations["create_view_v1_saved_views_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/saved-views/{view_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_view_v1_saved_views__view_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_view_v1_saved_views__view_id__patch"];
        trace?: never;
    };
    "/v1/holidays": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["holidays_v1_holidays_get"];
                put: operations["put_holidays_v1_holidays_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/approvals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["approvals_v1_approvals_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/action-drafts/{draft_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_draft_v1_action_drafts__draft_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/action-drafts/{draft_id}/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["execute_draft_v1_action_drafts__draft_id__execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/action-drafts/{draft_id}/discard": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["discard_draft_v1_action_drafts__draft_id__discard_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/mailbox": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["mailbox_v1_mailbox_get"];
                put: operations["put_mailbox_v1_mailbox_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/action-drafts/{draft_id}/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["confirm_request_v1_action_drafts__draft_id__confirm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-rules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_rules_v1_automation_rules_get"];
        put?: never;
                post: operations["create_rule_v1_automation_rules_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-rules/options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["rule_options_v1_automation_rules_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-rules/write": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["write_rule_v1_automation_rules_write_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-rules/try": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["try_rule_v1_automation_rules_try_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-rules/{rule_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_rule_v1_automation_rules__rule_id__delete"];
        options?: never;
        head?: never;
                patch: operations["patch_rule_v1_automation_rules__rule_id__patch"];
        trace?: never;
    };
    "/v1/automation-rules/{rule_id}/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["test_rule_v1_automation_rules__rule_id__test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/automation-runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["rule_runs_v1_automation_runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/custom-fields": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["list_fields_v1_custom_fields_get"];
        put?: never;
                post: operations["create_field_v1_custom_fields_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/custom-fields/write": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["write_fields_v1_custom_fields_write_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/custom-fields/proposed": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["proposed_values_v1_custom_fields_proposed_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/custom-fields/{field_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["patch_field_v1_custom_fields__field_id__patch"];
        trace?: never;
    };
    "/v1/applications/{application_id}/fields": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["application_fields_v1_applications__application_id__fields_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/fields/{field_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
                put: operations["set_field_v1_applications__application_id__fields__field_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/fields/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["read_fields_v1_applications__application_id__fields_read_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/report-builder/options": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["report_options_v1_report_builder_options_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/report-builder/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["run_report_v1_report_builder_run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/report-builder/write": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["write_report_v1_report_builder_write_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/report-builder/csv": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["report_csv_v1_report_builder_csv_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/saved-reports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["saved_reports_v1_saved_reports_get"];
        put?: never;
                post: operations["create_report_v1_saved_reports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/saved-reports/{report_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
                put: operations["update_report_v1_saved_reports__report_id__put"];
        post?: never;
                delete: operations["delete_report_v1_saved_reports__report_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/me/next-steps": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["next_steps_v1_me_next_steps_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/me/next-steps/hide": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["hide_step_v1_me_next_steps_hide_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/earlier-applicants": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["earlier_applicants_v1_jobs__job_id__earlier_applicants_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/earlier-applicants/find": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["find_earlier_v1_jobs__job_id__earlier_applicants_find_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/earlier-applicants/{row_id}/draft": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["draft_invitation_v1_jobs__job_id__earlier_applicants__row_id__draft_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/earlier-applicants/{row_id}/invite": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["invite_earlier_v1_jobs__job_id__earlier_applicants__row_id__invite_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/earlier-applicants/{row_id}/dismiss": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["dismiss_earlier_v1_jobs__job_id__earlier_applicants__row_id__dismiss_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/interviewers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["interviewers_v1_applications__application_id__interviewers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/applications/{application_id}/pay-check": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["pay_check_v1_applications__application_id__pay_check_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/funnel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["funnel_v1_reports_funnel_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/time-to-hire": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["time_to_hire_v1_reports_time_to_hire_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["sources_v1_reports_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/fairness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["fairness_v1_reports_fairness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/stage-durations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["stage_durations_v1_reports_stage_durations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/team-activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["team_activity_v1_reports_team_activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["jobs_report_v1_reports_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/reports/offers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["offers_v1_reports_offers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["create_export_v1_exports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/exports/{export_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_export_v1_exports__export_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/exports/{export_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["download_export_v1_exports__export_id__download_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_site_v1_careers_site_get"];
                put: operations["put_site_v1_careers_site_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["preview_site_v1_careers_site_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/domains": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["add_domain_v1_careers_site_domains_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/domains/{domain}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["domain_status_v1_careers_site_domains__domain__get"];
        put?: never;
        post?: never;
                delete: operations["delete_domain_v1_careers_site_domains__domain__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/publish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["publish_site_v1_careers_site_publish_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_versions_v1_careers_site_versions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/careers-site/versions/{version}/rollback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["rollback_site_v1_careers_site_versions__version__rollback_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/privacy/retention-policy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_retention_v1_privacy_retention_policy_get"];
                put: operations["put_retention_v1_privacy_retention_policy_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/privacy/dsr": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["dsr_list_v1_privacy_dsr_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/privacy/org-export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["org_export_v1_privacy_org_export_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["webhooks_v1_webhooks_get"];
        put?: never;
                post: operations["create_webhook_v1_webhooks_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks/{sub_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
                delete: operations["delete_webhook_v1_webhooks__sub_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks/{sub_id}/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["test_webhook_v1_webhooks__sub_id__test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/webhooks/{sub_id}/deliveries": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["webhook_deliveries_v1_webhooks__sub_id__deliveries_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/jobs/{job_id}/referral-links": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["referral_link_v1_jobs__job_id__referral_links_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/referrals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["referrals_v1_referrals_get"];
        put?: never;
                post: operations["create_referral_v1_referrals_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["staff_upload_v1_uploads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/imports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["imports_v1_imports_get"];
        put?: never;
                post: operations["create_import_v1_imports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/imports/{batch_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["get_import_v1_imports__batch_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/transfers/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["transfer_jobs_v1_transfers_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/transfers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["receive_transfer_v1_transfers_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/transfers/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["transfer_status_v1_transfers_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/handoffs/hires/{application_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["hire_handoff_v1_handoffs_hires__application_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/project-imports/niroo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["receive_project_v1_project_imports_niroo_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/project-imports/niroo/{hire_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["project_status_v1_project_imports_niroo__hire_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/captcha": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["captcha_challenge_v1_public_captcha_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/sites": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["sites_v1_public_sites_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/sites/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_v1_public_sites__slug__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/hosts/{host}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_by_host_v1_public_hosts__host__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/sites/{slug}/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_jobs_v1_public_sites__slug__jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/sites/{slug}/feeds/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_feed_v1_public_sites__slug__feeds__name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/sites/{slug}/jobs/{job_ref}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["site_job_v1_public_sites__slug__jobs__job_ref__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["public_job_v1_public_jobs__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/jobs/{job_id}/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["upload_v1_public_jobs__job_id__uploads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/jobs/{job_id}/apply": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["apply_v1_public_jobs__job_id__apply_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/tracking/{code}/click": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["click_v1_public_tracking__code__click_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/portal-links": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["portal_links_v1_public_portal_links_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["portal_status_v1_public_applications__token__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/human-review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["human_review_v1_public_applications__token__human_review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/withdraw": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["withdraw_v1_public_applications__token__withdraw_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/data-request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["data_request_v1_public_applications__token__data_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/slots": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["slots_v1_public_applications__token__slots_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/slots/{slot_id}/book": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["book_v1_public_applications__token__slots__slot_id__book_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/interviews/{interview_id}/reschedule": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reschedule_v1_public_applications__token__interviews__interview_id__reschedule_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/interviews/{interview_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["cancel_interview_v1_public_applications__token__interviews__interview_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/interviews/{interview_id}.ics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["ics_v1_public_applications__token__interviews__interview_id__ics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/offer": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["offer_v1_public_applications__token__offer_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/offer/otp": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["offer_otp_v1_public_applications__token__offer_otp_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/offer/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["accept_v1_public_applications__token__offer_accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/offer/decline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["decline_v1_public_applications__token__offer_decline_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/contact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
                patch: operations["contact_v1_public_applications__token__contact_patch"];
        trace?: never;
    };
    "/v1/public/applications/{token}/self-id": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["self_id_v1_public_applications__token__self_id_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/public/applications/{token}/uploads": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["portal_upload_v1_public_applications__token__uploads_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/tenants/{tenant_id}/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["tenant_health_v1_ops_tenants__tenant_id__health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/tenants/{tenant_id}/reindex": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["reindex_v1_ops_tenants__tenant_id__reindex_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/publications/{publication_id}/replay": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["replay_v1_ops_publications__publication_id__replay_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/careers-sites/{slug}/suspend": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["suspend_v1_ops_careers_sites__slug__suspend_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/careers-sites/{slug}/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
                post: operations["restore_v1_ops_careers_sites__slug__restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/screening/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
                get: operations["screening_metrics_v1_ops_screening_metrics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/v1/ops/holidays/{jalali_year}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
                put: operations["publish_holidays_v1_ops_holidays__jalali_year__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
                AcceptIn: {
                        otp_id: string;
                        code: string;
                        onboarding_consent: boolean;
        };
                AddTag: {
                        type: "add_tag";
                        tag: string;
        };
                AgainIn: {
                        subject: string;
                        body: string;
        };
                AiDraftIn: {
                        raw_text?: string | null;
                        languages: ("fa" | "en")[];
        };
                AiDraftOut: {
                        available: boolean;
                        title: string | null;
                        description_fa: string | null;
                        description_en: string | null;
                        missing_fields: string[];
                        inclusive_flags: components["schemas"]["InclusiveFlag"][];
                        suggested_criteria: components["schemas"]["CriterionIn-Output"][];
                        suggested_knockouts: components["schemas"]["KnockoutIn-Output"][];
                        prompt_version: string | null;
                        missing: string[];
        };
                AnswerIn: {
                        question_id: string;
                        value?: unknown;
        };
                AnswerOut: {
                        question_id: string;
                        label: string;
                        value: unknown;
                        knockout: boolean;
                        flag: string | null;
        };
                ApplicationCreate: {
                        name: string;
                        email?: string | null;
                        phone?: string | null;
                        city?: string | null;
                        headline?: string | null;
                        note?: string | null;
                        resume_file_id?: string | null;
                        resume_name?: string | null;
                        resume_type?: string | null;
                        source: "manual" | "quick_add" | "upload" | "referral" | "board" | "email";
                        source_channel?: string | null;
                        referrer_user_id?: string | null;
                        stage_id?: string | null;
        };
                ApplicationCreated: {
                        application_id: string;
                        candidate_id: string;
                        duplicate: boolean;
                        existing_application_id: string | null;
        };
                "ApplicationFormIO-Input": {
                        fields: components["schemas"]["FormField-Input"][];
                        questions?: components["schemas"]["FormQuestion-Input"][];
                        self_id_enabled: boolean;
                        version?: number | null;
        };
                "ApplicationFormIO-Output": {
                        fields: components["schemas"]["FormField-Output"][];
                        questions: components["schemas"]["FormQuestion-Output"][];
                        self_id_enabled: boolean;
                        version: number | null;
        };
                ApplicationOut: {
                        id: string;
                        job_id: string;
                        job_title: string;
            candidate: components["schemas"]["CandidateBrief"];
            stage: components["schemas"]["StageOut"];
                        start_date: string | null;
                        status: string;
            source: components["schemas"]["SourceOut"];
                        extra_sources: {
                [key: string]: unknown;
            }[];
                        band: ("A" | "B" | "C" | "insufficient") | null;
                        screening_status: string;
                        needs_review: boolean;
                        knockout_flags: {
                [key: string]: unknown;
            }[];
                        answers: components["schemas"]["AnswerOut"][];
                        cover_letter: string | null;
            resume: components["schemas"]["ResumeOut"];
                        tags: string[];
                        owner_id: string | null;
                        applied_at: string;
                        stage_entered_at: string;
                        days_in_stage: number;
                        rejection_reason_code: string | null;
                        rejection_send_at: string | null;
                        rejection_notified: boolean;
                        hired_at: string | null;
                        undo_until: string | null;
            votes: components["schemas"]["VoteSummary"];
                        following: boolean;
                        intake_status: string;
                        version: number;
                        referrer_user_id: string | null;
                        capabilities: {
                [key: string]: boolean;
            };
                        offer: {
                [key: string]: unknown;
            } | null;
                        interviews: {
                [key: string]: unknown;
            }[];
                        review_request: {
                [key: string]: unknown;
            } | null;
        };
                ApplicationPatch: {
                        tags?: string[] | null;
                        owner_id?: string | null;
                        source_type?: ("careers" | "resana" | "email" | "upload" | "zip" | "csv" | "quick_add" | "referral" | "transfer" | "manual" | "board" | "import") | null;
                        source_channel?: string | null;
        };
                ApplyIn: {
                        name: string;
                        phone: string;
                        email?: string | null;
                        city?: string | null;
                        cover_letter?: string | null;
                        links?: string[];
                        resume_upload_id?: string | null;
                        resume_name?: string | null;
                        resume_type?: string | null;
                        resume_size?: number | null;
                        answers?: components["schemas"]["AnswerIn"][];
                        consents?: {
                [key: string]: boolean;
            };
                        tracking_code?: string | null;
                        referral_code?: string | null;
                        captcha_token?: string | null;
                        locale: "fa" | "en";
        };
                AskReview: {
                        type: "ask_review";
        };
                AssignIn: {
                        reviewer_id: string;
        };
                AssignOwner: {
                        type: "assign_owner";
                        user_id: string;
        };
                BulkIn: {
                        action: "move" | "tag" | "assign" | "message" | "reject" | "export";
                        application_ids: string[];
                        params?: {
                [key: string]: unknown;
            };
                        confirm_count?: number | null;
        };
                BulkMovePreviewIn: {
                        job_id: string;
                        application_ids: string[];
                        to_stage_id: string;
        };
                CancelIn: {
                        reason?: string | null;
        };
                CandidateBrief: {
                        id: string;
                        display_name: string;
                        anonymized: boolean;
                        name: string | null;
                        name_latin: string | null;
                        headline: string | null;
                        city: string | null;
                        emails: string[];
                        phones: string[];
                        links: string[];
                        contact_hidden: boolean;
                        profile: {
                [key: string]: unknown;
            };
                        field_sources: {
                [key: string]: unknown;
            };
                        talent_pool_opt_in: boolean;
        };
                CandidatePatch: {
                        name?: string | null;
                        name_latin?: string | null;
                        headline?: string | null;
                        city?: string | null;
                        links?: string[] | null;
                        tags?: string[] | null;
                        add_email?: string | null;
                        add_phone?: string | null;
                        review_contact?: ("email" | "phone") | null;
                        review_version?: number | null;
                        profile?: {
                [key: string]: unknown;
            } | null;
        };
                CareersDraftIn: {
                        slug?: string | null;
            theme?: components["schemas"]["ThemeIn"] | null;
                        headline?: components["schemas"]["LocalizedText"] | string | null;
                        intro?: components["schemas"]["LocalizedText"] | string | null;
                        benefits?: (components["schemas"]["LocalizedText"] | string)[] | null;
                        team?: components["schemas"]["TeamMemberIn"][] | null;
                        faq?: components["schemas"]["FaqIn"][] | null;
                        sections?: ("intro" | "benefits" | "team" | "jobs" | "faq")[] | null;
        };
                ChannelChoice: {
                        channel: string;
                        connection_id?: string | null;
                        mode?: ("resana" | "careers" | "api" | "own_channel" | "guided_manual" | "feed" | "companion") | null;
                        scheduled_at?: string | null;
        };
                ChannelSummary: {
                        id: string;
                        channel: string;
                        label: string;
                        mode: string;
                        status: string;
                        applies: number;
        };
                ClickIn: {
                        visitor: string;
        };
                CloseIn: {
                        reason: "filled" | "cancelled" | "expired";
                        notify_open_applications: boolean;
        };
                Condition: {
                        field: string;
                        op: "is" | "is_not" | "contains" | "at_least" | "at_most" | "empty" | "not_empty";
                        value?: string | number | boolean | string[] | null;
        };
                ContactIn: {
                        email?: string | null;
                        phone?: string | null;
                        resume_upload_id?: string | null;
                        resume_name?: string | null;
                        resume_type?: string | null;
        };
                "CriterionIn-Input": {
                        id?: string | null;
                        text: string;
                        kind: "must" | "nice";
                        weight: number;
                        skill_ref?: string | null;
        };
                "CriterionIn-Output": {
                        id: string | null;
                        text: string;
                        kind: "must" | "nice";
                        weight: number;
                        skill_ref: string | null;
        };
                CriterionOut: {
                        id: string;
                        text: string;
                        kind: "must" | "nice";
                        weight: number;
                        skill_ref: string | null;
                        suggested: boolean;
        };
                DataRequestIn: {
                        kind: string;
                        otp_id?: string | null;
                        code?: string | null;
        };
                DeclineIn: {
                        reason_code?: string | null;
        };
                DepartmentIO: {
                        id?: string | null;
                        name: string;
                        parent_id?: string | null;
                        active: boolean;
        };
                DomainIn: {
                        domain: string;
        };
                DraftComparison: {
                        based_on_title: string;
                        original_text: string;
            suggestion: components["schemas"]["AiDraftOut"];
        };
                DraftIn: {
                        kind: "ack" | "reviewing" | "invite" | "reminder" | "followup" | "reply" | "reject";
                        notes?: string | null;
                        candidate_message?: string | null;
                        tone: "warm" | "formal" | "brief";
                        locale?: ("fa" | "en") | null;
        };
                DraftState: {
                        state: "preparing" | "ready" | "failed";
                        asked_at: string;
                        missing: string[];
                        kept: string[];
        };
                ExportIn: {
                        kind: string;
                        filters?: {
                [key: string]: unknown;
            };
        };
                FaqIn: {
                        q: components["schemas"]["LocalizedText"] | string;
                        a: components["schemas"]["LocalizedText"] | string;
        };
                FieldSpec: {
                        label: string;
                        label_en?: string | null;
                        kind: "text" | "number" | "yes_no" | "date" | "choice";
                        options?: string[];
                        hint?: string | null;
                        from_resume: boolean;
                        job_id?: string | null;
                        active: boolean;
        };
                FileIn: {
                        name: string;
                        content_type: string;
                        size: number;
                        application_id?: string | null;
        };
                "FormField-Input": {
                        key: "name" | "phone" | "email" | "resume" | "cover_letter" | "city" | "linkedin" | "portfolio";
                        required: boolean;
        };
                "FormField-Output": {
                        key: "name" | "phone" | "email" | "resume" | "cover_letter" | "city" | "linkedin" | "portfolio";
                        required: boolean;
        };
                "FormQuestion-Input": {
                        id?: string | null;
                        type: "text" | "choice" | "yes_no" | "number" | "file";
                        label_fa: string;
                        label_en?: string | null;
                        options?: string[];
                        required: boolean;
                        knockout_ref?: string | null;
        };
                "FormQuestion-Output": {
                        id: string | null;
                        type: "text" | "choice" | "yes_no" | "number" | "file";
                        label_fa: string;
                        label_en: string | null;
                        options: string[];
                        required: boolean;
                        knockout_ref: string | null;
        };
                HTTPValidationError: {
                        detail?: components["schemas"]["ValidationError"][];
        };
                HideStep: {
                        key: string;
        };
                HireIn: {
                        start_date: string;
                        note?: string | null;
        };
                ImportIn: {
                        job_id: string;
                        kind: string;
                        csv_text?: string | null;
                        file_id?: string | null;
                        column_map?: {
                [key: string]: string;
            };
                        preview: boolean;
        };
                InclusiveCheckOut: {
                        flags: components["schemas"]["InclusiveFlag"][];
                        unresolved: components["schemas"]["InclusiveFlag"][];
                        ai_available: boolean;
        };
                InclusiveFlag: {
                        span: number[];
                        text: string;
                        category: string;
                        suggestion: string;
                        source: string;
        };
                "InclusiveOverride-Input": {
                        category: string;
                        text: string;
                        justification: string;
                        by?: string | null;
                        at?: string | null;
        };
                "InclusiveOverride-Output": {
                        category: string;
                        text: string;
                        justification: string;
                        by: string | null;
                        at: string | null;
        };
                InterviewIn: {
                        application_id: string;
                        kind: string;
                        interviewer_ids: string[];
                        duration_min: number;
                        window_from?: string | null;
                        window_to?: string | null;
                        slots_count: number;
                        location_id?: string | null;
                        meeting_url?: string | null;
                        manual_slots?: components["schemas"]["SlotIn"][] | null;
                        over_limit: boolean;
        };
                InterviewPatch: {
                        meeting_url?: string | null;
                        location_id?: string | null;
                        interviewer_ids?: string[] | null;
        };
                InviteIn: {
                        email: string;
                        name: string;
                        role: string;
        };
                InviteToSchedule: {
                        type: "invite_to_schedule";
                        template_kind: string;
                        template_id?: string | null;
                        channels: ("email" | "sms")[];
        };
                JobAccessPreview: {
                        org_id: string;
                        user_id: string;
            current: components["schemas"]["Role"];
            proposed: components["schemas"]["Role"];
                        jobs: components["schemas"]["JobImpact"][];
        };
                JobCounts: {
                        total: number;
                        new: number;
                        needs_review: number;
                        active: number;
                        hired: number;
        };
                JobCreate: {
                        title: string;
                        title_en?: string | null;
                        raw_text?: string | null;
                        template_id?: string | null;
                        copy_from_job_id?: string | null;
                        department_id?: string | null;
                        location_id?: string | null;
                        city?: string | null;
                        remote_type: "onsite" | "hybrid" | "remote";
                        employment_type: "full_time" | "part_time" | "contract" | "internship";
                        seniority?: string | null;
            salary?: components["schemas"]["Salary-Input"] | null;
                        headcount: number;
                        description_fa?: string | null;
                        description_en?: string | null;
                        languages: ("fa" | "en")[];
        };
                JobImpact: {
                        job_id: string;
                        title: string;
                        on_team: boolean;
            before: components["schemas"]["Permissions"];
            after: components["schemas"]["Permissions"];
        };
                JobOut: {
                        id: string;
                        slug: string;
                        title: string;
                        title_en: string | null;
                        status: "draft" | "pending_approval" | "open" | "paused" | "closed" | "filled" | "archived";
                        department_id: string | null;
                        department: string | null;
                        location_id: string | null;
                        location: string | null;
                        city: string | null;
                        remote_type: string;
                        employment_type: string;
                        seniority: string | null;
            salary: components["schemas"]["Salary-Output"];
                        salary_in_words: {
                [key: string]: string;
            } | null;
                        salary_warning: ("too_low" | "too_high") | null;
                        headcount: number;
                        hired_count: number;
                        description_fa: string;
                        description_en: string | null;
                        pipeline_id: string | null;
                        owner_id: string;
                        criteria: components["schemas"]["CriterionOut"][];
                        knockouts: components["schemas"]["KnockoutOut"][];
                        criteria_version: number;
                        criteria_confirmed_by: string | null;
                        criteria_confirmed_at: string | null;
                        inclusive_flags: components["schemas"]["InclusiveFlag"][];
                        unresolved_flags: components["schemas"]["InclusiveFlag"][];
                        inclusive_overrides: components["schemas"]["InclusiveOverride-Output"][];
                        team: components["schemas"]["TeamMemberOut"][];
            counts: components["schemas"]["JobCounts"];
                        channels: components["schemas"]["ChannelSummary"][];
                        approval: {
                [key: string]: unknown;
            } | null;
                        careers_url: string | null;
                        ai_meta: {
                [key: string]: unknown;
            };
            draft: components["schemas"]["DraftState"] | null;
            draft_comparison: components["schemas"]["DraftComparison"] | null;
                        auto_screen: boolean;
                        auto_ack: boolean;
                        content_version: number;
                        approved_version: number | null;
                        version: number;
                        published_at: string | null;
                        closed_at: string | null;
                        closed_reason: string | null;
                        created_at: string;
                        updated_at: string;
                        my_team_role: string | null;
                        capabilities: {
                [key: string]: boolean;
            };
                        inbound_address: string | null;
        };
                JobPatch: {
                        title?: string | null;
                        title_en?: string | null;
                        department_id?: string | null;
                        location_id?: string | null;
                        city?: string | null;
                        remote_type?: ("onsite" | "hybrid" | "remote") | null;
                        employment_type?: ("full_time" | "part_time" | "contract" | "internship") | null;
                        seniority?: string | null;
            salary?: components["schemas"]["Salary-Input"] | null;
                        headcount?: number | null;
                        description_fa?: string | null;
                        description_en?: string | null;
                        criteria?: components["schemas"]["CriterionIn-Input"][] | null;
                        knockouts?: components["schemas"]["KnockoutIn-Input"][] | null;
                        inclusive_overrides?: components["schemas"]["InclusiveOverride-Input"][] | null;
                        auto_screen?: boolean | null;
                        auto_ack?: boolean | null;
                        typo_only: boolean;
        };
                JobTemplateIO: {
                        id?: string | null;
                        name: string;
                        title: string;
                        department_id?: string | null;
                        description_fa: string;
                        description_en?: string | null;
                        criteria?: components["schemas"]["CriterionIn-Input"][];
                        knockouts?: components["schemas"]["KnockoutIn-Input"][];
                        employment_type: "full_time" | "part_time" | "contract" | "internship";
                        remote_type: "onsite" | "hybrid" | "remote";
                        pipeline_id?: string | null;
                        default_team?: {
                [key: string]: string;
            }[];
        };
                KitIn: {
                        stage_id: string;
                        duration_min: number;
                        questions?: string[];
                        attributes?: {
                [key: string]: string;
            }[];
        };
                "KnockoutIn-Input": {
                        id?: string | null;
                        question: string;
                        answer_type: "yes_no" | "number" | "choice";
                        expected?: unknown;
                        justification: string;
        };
                "KnockoutIn-Output": {
                        id: string | null;
                        question: string;
                        answer_type: "yes_no" | "number" | "choice";
                        expected: unknown;
                        justification: string;
        };
                KnockoutOut: {
                        id: string;
                        question: string;
                        answer_type: "yes_no" | "number" | "choice";
                        expected: unknown;
                        justification: string;
        };
                LocalizedText: {
                        fa: string;
                        en: string;
        };
                LocationIO: {
                        id?: string | null;
                        name: string;
                        city: string;
                        address?: string | null;
                        map_url?: string | null;
                        timezone: string;
                        active: boolean;
        };
                LookupIn: {
                        email?: string | null;
                        phone?: string | null;
        };
                MailboxIn: {
                        connection_id: string;
                        label: string;
        };
                MarkPostedIn: {
                        url: string;
        };
                MeOut: {
                        user: {
                [key: string]: unknown;
            };
                        org: {
                [key: string]: unknown;
            };
                        role: string;
                        capabilities: {
                [key: string]: string;
            };
                        settings: {
                [key: string]: unknown;
            };
                        org_settings: {
                [key: string]: unknown;
            };
                        careers_slug: string | null;
                        plan: {
                [key: string]: unknown;
            } | null;
        };
                MergeIn: {
                        other_candidate_id: string;
        };
                "Money-Input": {
                        amount: number;
                        currency: "IRR" | "USD";
        };
                "Money-Output": {
                        amount: number;
                        currency: "IRR" | "USD";
        };
                MoveIn: {
                        to_stage_id: string;
                        note?: string | null;
        };
                MoveOut: {
                        application_id: string;
                        from_stage: string;
                        to_stage: string;
                        undo_until: string;
                        held_actions: {
                [key: string]: unknown;
            }[];
        };
                MoveToStage: {
                        type: "move_to_stage";
                        stage_id: string;
        };
                NirooProject: {
                        hire_id: string;
                        user_id: string;
                        title: string;
                        city: string | null;
                        employment_type: "part_time" | "full_time";
                        headcount: number;
                        salary_min?: number | null;
                        salary_max?: number | null;
                        show_salary: boolean;
        };
                NoteIn: {
                        body: string;
                        mentions?: string[];
                        visibility: "team" | "private";
        };
                NoteOut: {
                        id: string;
                        application_id: string;
                        author: {
                [key: string]: unknown;
            };
                        body: string;
                        mentions: string[];
                        visibility: string;
                        edited: boolean;
                        created_at: string;
                        updated_at: string;
                        mentioned_outside_team: string[];
        };
                NotePatch: {
                        body: string;
        };
                NotifyTeam: {
                        type: "notify_team";
                        to: "owner" | "team";
                        note?: string | null;
        };
                OfferIn: {
                        template_id?: string | null;
            salary: components["schemas"]["Money-Input"];
                        benefits?: string | null;
                        start_date: string;
                        employment_type: "full_time" | "part_time" | "contract" | "internship";
                        probation_months: number;
                        location_id?: string | null;
                        expires_at?: string | null;
        };
                OfferPatch: {
                        template_id?: string | null;
            salary?: components["schemas"]["Money-Input"] | null;
                        benefits?: string | null;
                        start_date?: string | null;
                        employment_type?: ("full_time" | "part_time" | "contract" | "internship") | null;
                        probation_months?: number | null;
                        location_id?: string | null;
                        expires_at?: string | null;
        };
                OfferTemplateIn: {
                        name: string;
                        locale: "fa" | "en";
                        body_html: string;
                        requires_approval: boolean;
        };
                Permissions: {
                        candidates: "none" | "assigned" | "all";
                        team: boolean;
                        export: boolean;
        };
                PipelineIn: {
                        name?: string | null;
                        stages: components["schemas"]["StageIn"][];
        };
                PipelineOut: {
                        id: string;
                        name: string;
                        is_template: boolean;
                        job_id: string | null;
                        version: number;
                        stages: components["schemas"]["StageOut"][];
        };
                PortalLinkIn: {
                        contact: string;
                        locale: "fa" | "en";
        };
                PostingPatch: {
                        variant_text?: string | null;
                        scheduled_at?: string | null;
                        expires_at?: string | null;
                        cost_amount?: number | null;
        };
                PrepareIn: {
                        raw_text?: string | null;
                        languages?: ("fa" | "en")[] | null;
        };
                PreviewIn: {
                        channel: "email" | "sms";
                        template_id?: string | null;
                        subject?: string | null;
                        body?: string | null;
                        application_id?: string | null;
        };
                ProjectReceipt: {
                        job_id: string;
                        duplicate: boolean;
        };
                ProjectStatus: {
                        job_id: string;
                        status: string;
                        headcount: number;
                        applications: number;
                        interviewing: number;
                        offers: number;
                        hired: number;
                        updated_at: string;
        };
                PublishIn: {
                        channels: components["schemas"]["ChannelChoice"][];
                        scheduled_at?: string | null;
        };
                ReassignIn: {
                        from_user_id: string;
                        to_user_id: string;
                        reason?: string | null;
        };
                RecordIn: {
                        response: "accepted" | "declined";
                        evidence: string;
                        reason_code?: string | null;
        };
                ReferralIn: {
                        job_id: string;
                        referrer_user_id: string;
                        name: string;
                        email?: string | null;
                        phone?: string | null;
                        relationship?: string | null;
                        external_ref?: string | null;
        };
                ReferralLinkIn: {
                        referrer_user_id: string;
        };
                RejectIn: {
                        reason_code: string;
                        template_id?: string | null;
                        send: "default" | "now" | "scheduled" | "none";
                        send_at?: string | null;
                        channel: "email" | "sms" | "both";
                        subject?: string | null;
                        body?: string | null;
        };
                ReportIn: {
                        name: string;
            spec: components["schemas"]["ReportSpec"];
                        shared: boolean;
                        sentence?: string | null;
        };
                ReportSpec: {
                        measures: ("applications" | "active" | "interviewed" | "offers" | "hires" | "rejected" | "withdrawn" | "interview_rate" | "offer_rate" | "hire_rate" | "days_to_hire" | "hours_to_first_review" | "days_in_stage" | "average_field")[];
                        group_by: string;
                        split_by?: string | null;
                        filters?: components["schemas"]["Condition"][];
                        match: "all" | "any";
                        job_ids?: string[];
                        days: number;
                        chart: "table" | "bars";
                        field?: string | null;
        };
                RescreenIn: {
                        dry_run: boolean;
                        scope: "all" | "active" | "needs_review";
        };
                RescreenOut: {
                        applications: number;
                        quota_needed: number;
                        quota_remaining: number | null;
                        queued: boolean;
        };
                ResolveIn: {
                        outcome: string;
                        resolution: string;
        };
                ResumeOut: {
                        file_id: string | null;
                        name: string | null;
                        parse_status: string;
                        pages: string[];
                        anonymized: boolean;
        };
                RetentionIn: {
                        rejected_months: number;
                        pool_months: number;
                        hired_export_days: number;
        };
                RevealIn: {
                        reason: string;
        };
                Role: "owner" | "admin" | "recruiter" | "hiring_manager" | "interviewer" | "viewer" | "employee";
                RuleSpec: {
                        name: string;
                        trigger: "stage_entered" | "application_received" | "screening_done" | "time_in_stage" | "interview_finished" | "offer_waiting";
                        stage_id?: string | null;
                        job_id?: string | null;
                        after_hours?: number | null;
                        match: "all" | "any";
                        conditions?: components["schemas"]["Condition"][];
                        actions: (components["schemas"]["SendMessage"] | components["schemas"]["InviteToSchedule"] | components["schemas"]["NotifyTeam"] | components["schemas"]["AddTag"] | components["schemas"]["AssignOwner"] | components["schemas"]["MoveToStage"] | components["schemas"]["AskReview"])[];
                        approval: boolean;
                        include_existing: boolean;
                        enabled: boolean;
                        sentence?: string | null;
        };
                RuleTestIn: {
                        application_id: string;
        };
                RuleTryIn: {
            rule: components["schemas"]["RuleSpec"];
                        days: number;
        };
                "Salary-Input": {
            min?: components["schemas"]["Money-Input"] | null;
            max?: components["schemas"]["Money-Input"] | null;
                        period: "monthly" | "hourly" | "project";
                        visible: boolean;
        };
                "Salary-Output": {
            min: components["schemas"]["Money-Output"] | null;
            max: components["schemas"]["Money-Output"] | null;
                        period: "monthly" | "hourly" | "project";
                        visible: boolean;
        };
                ScorecardIn: {
                        attributes: {
                [key: string]: unknown;
            }[];
                        recommendation: string;
                        notes?: string | null;
        };
                ScreeningCriterionOut: {
                        criterion_id: string;
                        text: string;
                        kind: string;
                        weight: number;
                        verdict: "met" | "partial" | "not_met" | "unknown";
                        evidence: {
                [key: string]: unknown;
            }[];
        };
                ScreeningOut: {
                        application_id: string;
                        status: string;
                        band: ("A" | "B" | "C" | "insufficient") | null;
                        match_score: number | null;
                        anonymized: boolean;
                        criteria: components["schemas"]["ScreeningCriterionOut"][];
                        knockouts: {
                [key: string]: unknown;
            }[];
                        review: {
                [key: string]: unknown;
            };
                        model_version: string | null;
                        prompt_version: string | null;
                        criteria_version: number | null;
                        created_at: string | null;
        };
                ScreeningReviewIn: {
                        decision: "accept" | "override";
                        band?: ("A" | "B" | "C" | "insufficient") | null;
                        reason_code?: string | null;
                        note?: string | null;
        };
                SelfIdIn: {
                        gender?: string | null;
                        age_band?: string | null;
        };
                SendMessage: {
                        type: "send_message";
                        template_kind: string;
                        template_id?: string | null;
                        channels: ("email" | "sms")[];
                        subject?: string | null;
                        body?: string | null;
        };
                SentenceIn: {
                        sentence: string;
                        job_id?: string | null;
        };
                SlotIn: {
                        start: string;
                        end: string;
        };
                SourceOut: {
                        type: string;
                        channel: string | null;
                        posting_id: string | null;
                        referrer_user_id: string | null;
        };
                StaffUploadIn: {
                        name: string;
                        content_type: string;
                        size: number;
                        purpose: string;
        };
                StageIn: {
                        id?: string | null;
                        name: string;
                        name_en?: string | null;
                        category: "applied" | "screen" | "assessment" | "interview" | "offer" | "hired" | "rejected";
                        sla_hours?: number | null;
                        anonymous?: boolean | null;
                        kit?: {
                [key: string]: unknown;
            } | null;
                        move_applications_to?: string | null;
        };
                StageOut: {
                        id: string;
                        name: string;
                        name_en: string | null;
                        position: number;
                        category: string;
                        core_status: string;
                        sla_hours: number | null;
                        anonymous: boolean;
                        kit: {
                [key: string]: unknown;
            } | null;
                        count: number;
                        application_count: number;
        };
                SubmitIn: {
                        channels?: components["schemas"]["ChannelChoice"][];
                        scheduled_at?: string | null;
        };
                TagIn: {
                        name: string;
                        color: string;
        };
                TeamIn: {
                        members: {
                [key: string]: string;
            }[];
        };
                TeamMemberIn: {
                        name: string;
                        role?: components["schemas"]["LocalizedText"] | string | null;
                        photo_url?: string | null;
        };
                TeamMemberOut: {
                        user_id: string;
                        name: string;
                        role_in_job: string;
                        email: string | null;
        };
                TemplateIn: {
                        kind: string;
                        channel: "email" | "sms";
                        locale: "fa" | "en";
                        name: string;
                        subject?: string | null;
                        body: string;
                        scope: "org" | "personal";
                        active: boolean;
        };
                ThemeIn: {
                        accent?: string | null;
                        logo_url?: string | null;
                        font?: ("vazirmatn" | "sora") | null;
                        mode?: ("light" | "dark") | null;
        };
                TransferCandidate: {
                        name: string;
                        email?: string | null;
                        phone?: string | null;
                        city?: string | null;
                        headline?: string | null;
                        links?: string[];
        };
                TransferJob: {
                        id: string;
                        title: string;
                        city: string | null;
                        status: "open" | "paused";
        };
                TransferJobPage: {
                        items: components["schemas"]["TransferJob"][];
                        next_cursor: string | null;
        };
                TransferReceipt: {
                        application_id: string;
                        candidate_id: string;
                        job_id: string;
                        duplicate: boolean;
        };
                TransferSource: {
                        product: string;
                        ref: string;
        };
                UploadIn: {
                        name: string;
                        content_type: string;
                        size: number;
        };
                UserSettingsPatch: {
                        locale?: string | null;
                        calendar?: string | null;
                        default_view?: string | null;
                        calendar_connection_id?: string | null;
                        signature?: string | null;
                        theme?: string | null;
        };
                ValidationError: {
                        loc: (string | number)[];
                        msg: string;
                        type: string;
                        input?: unknown;
                        ctx?: Record<string, never>;
        };
                ValueIn: {
                        value?: string | number | boolean | null;
        };
                ViewIn: {
                        name: string;
                        scope: string;
                        filters?: {
                [key: string]: unknown;
            };
                        sort?: string | null;
                        columns?: string[];
                        shared: boolean;
                        job_id?: string | null;
        };
                VoteIn: {
                        vote: "strong_no" | "no" | "yes" | "strong_yes";
        };
                VoteSummary: {
                        mine: string | null;
                        hidden: boolean;
                        tally: {
                [key: string]: number;
            } | null;
                        count: number;
        };
                WebhookIn: {
                        url: string;
                        events: string[];
        };
                WithdrawIn: {
                        reason?: string | null;
        };
                kadr_api__api__v1__ecosystem__TransferIn: {
                        job_id: string;
            candidate: components["schemas"]["TransferCandidate"];
            source: components["schemas"]["TransferSource"];
                        consent_basis?: string | null;
        };
                kadr_api__api__v1__messages__SendIn: {
                        kind: string;
                        channels: ("email" | "sms")[];
                        template_id?: string | null;
                        subject?: string | null;
                        body?: string | null;
        };
                kadr_api__api__v1__offers__DecisionIn: {
                        comment?: string | null;
        };
                kadr_api__api__v1__offers__SendIn: {
                        channels: ("email" | "sms")[];
                        expires_at?: string | null;
        };
                kadr_api__api__v1__ops__HolidayIn: {
                        date: string;
                        title: string;
        };
                kadr_api__api__v1__public__ReasonIn: {
                        reason?: string | null;
        };
                kadr_api__api__v1__settings__HolidayIn: {
                        date: string;
                        title: string;
                        title_en?: string | null;
        };
                kadr_api__api__v1__settings__ReasonIn: {
                        code: string;
                        label_fa: string;
                        label_en: string;
                        candidate_facing: boolean;
                        active: boolean;
        };
                kadr_api__schemas__applications__ReopenIn: {
                        stage_id?: string | null;
                        message_body?: string | null;
                        template_id?: string | null;
        };
                kadr_api__schemas__applications__TransferIn: {
                        to_job_id: string;
                        rescreen: boolean;
        };
                kadr_api__schemas__jobs__DecisionIn: {
                        comment?: string | null;
                        channels?: components["schemas"]["ChannelChoice"][] | null;
        };
                kadr_api__schemas__jobs__ReopenIn: {
                        headcount?: number | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    me_v1_me_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    my_tasks_v1_me_tasks_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_my_settings_v1_me_settings_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_my_settings_v1_me_settings_patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserSettingsPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    members_v1_members_get: {
        parameters: {
            query?: {
                refresh?: boolean;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_access_v1_members__user_id__job_access_get: {
        parameters: {
            query: {
                role: components["schemas"]["Role"];
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobAccessPreview"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    invite_v1_members_invitations_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InviteIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    org_v1_org_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_jobs_v1_jobs_get: {
        parameters: {
            query?: {
                status?: string | null;
                department_id?: string | null;
                location_id?: string | null;
                owner_id?: string | null;
                q?: string | null;
                updated_since?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_job_v1_jobs_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobCreate"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_job_v1_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_job_v1_jobs__job_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_job_v1_jobs__job_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ai_draft_v1_jobs__job_id__ai_draft_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AiDraftIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AiDraftOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    prepare_v1_jobs__job_id__prepare_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PrepareIn"];
            };
        };
        responses: {
                        202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    inclusive_check_v1_jobs__job_id__inclusive_check_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InclusiveCheckOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    confirm_criteria_v1_jobs__job_id__criteria_confirm_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_v1_jobs__job_id__submit_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SubmitIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approve_v1_jobs__job_id__approve_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__schemas__jobs__DecisionIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_changes_v1_jobs__job_id__request_changes_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__schemas__jobs__DecisionIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    duplicate_v1_jobs__job_id__duplicate_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pause_v1_jobs__job_id__pause_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_v1_jobs__job_id__resume_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    close_v1_jobs__job_id__close_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CloseIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reopen_v1_jobs__job_id__reopen_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__schemas__jobs__ReopenIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    archive_v1_jobs__job_id__archive_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_team_v1_jobs__job_id__team_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_team_v1_jobs__job_id__team_put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TeamIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_form_v1_jobs__job_id__application_form_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationFormIO-Output"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_form_v1_jobs__job_id__application_form_put: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApplicationFormIO-Input"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationFormIO-Output"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rescreen_v1_jobs__job_id__rescreen_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RescreenIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RescreenOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    inbound_address_v1_jobs__job_id__inbound_address_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_activity_v1_jobs__job_id__activity_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_templates_v1_job_templates_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_template_v1_job_templates_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobTemplateIO"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_template_v1_job_templates__template_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_template_v1_job_templates__template_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_template_v1_job_templates__template_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobTemplateIO"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    departments_v1_departments_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_department_v1_departments_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DepartmentIO"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_department_v1_departments__dep_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                dep_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_department_v1_departments__dep_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                dep_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DepartmentIO"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    locations_v1_locations_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_location_v1_locations_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LocationIO"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_location_v1_locations__loc_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                loc_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_location_v1_locations__loc_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                loc_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LocationIO"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    channels_v1_channels_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_companion_v1_jobs__job_id__companion_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sync_applicants_v1_publications__publication_id__sync_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_feeds_v1_feeds_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_publications_v1_jobs__job_id__publications_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_v1_jobs__job_id__publications_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PublishIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_publication_v1_publications__publication_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_v1_publications__publication_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_publication_v1_publications__publication_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PostingPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mark_posted_v1_publications__publication_id__mark_posted_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MarkPostedIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_v1_publications__publication_id__retry_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_pipeline_v1_jobs__job_id__pipeline_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PipelineOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compare_applications_v1_jobs__job_id__compare_get: {
        parameters: {
            query?: {
                ids?: string;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    job_applications_v1_jobs__job_id__applications_get: {
        parameters: {
            query?: {
                stage_id?: string | null;
                stage_category?: string | null;
                band?: string | null;
                status?: string | null;
                q?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_application_v1_jobs__job_id__applications_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApplicationCreate"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationCreated"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    all_applications_v1_applications_get: {
        parameters: {
            query?: {
                stage_category?: string | null;
                band?: string | null;
                source?: string | null;
                tag?: string | null;
                owner_id?: string | null;
                needs_review?: boolean | null;
                stale_days?: number | null;
                applied_from?: string | null;
                applied_to?: string | null;
                status?: string | null;
                q?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_application_v1_applications__application_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_application_v1_applications__application_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApplicationPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    activity_v1_applications__application_id__activity_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    shared_review_v1_applications__application_id__shared__activity_id__review_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
                activity_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resume_v1_applications__application_id__resume_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    move_v1_applications__application_id__move_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MoveIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MoveOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    undo_v1_applications__application_id__undo_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reject_v1_applications__application_id__reject_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RejectIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_reject_v1_applications__application_id__reject_cancel_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reopen_v1_applications__application_id__reopen_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__schemas__applications__ReopenIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hire_v1_applications__application_id__hire_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HireIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    transfer_v1_applications__application_id__transfer_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__schemas__applications__TransferIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    follow_v1_applications__application_id__follow_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    unfollow_v1_applications__application_id__follow_delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reveal_v1_applications__application_id__reveal_identity_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RevealIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApplicationOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_bulk_move_v1_applications_bulk_preview_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BulkMovePreviewIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bulk_v1_applications_bulk_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BulkIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bulk_operation_v1_bulk_operations__operation_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                operation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_v1_stream_get: {
        parameters: {
            query?: {
                job_id?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_screening_v1_applications__application_id__screening_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScreeningOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_screening_v1_applications__application_id__screening_review_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScreeningReviewIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rerun_v1_applications__application_id__screening_rerun_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_queue_v1_review_queue_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                sort?: string;
                limit?: number;
                rows_from?: number;
                                q?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rejection_proposals_v1_rejection_proposals_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_requests_v1_review_requests_get: {
        parameters: {
            query?: {
                status?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_review_v1_review_requests__request_id__assign_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssignIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolve_v1_review_requests__request_id__resolve_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                request_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResolveIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_notes_v1_applications__application_id__notes_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_note_v1_applications__application_id__notes_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NoteIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NoteOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_note_v1_notes__note_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                note_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    edit_note_v1_notes__note_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                note_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NotePatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NoteOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_votes_v1_applications__application_id__votes_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    vote_v1_applications__application_id__votes_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VoteIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    tags_v1_tags_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_tag_v1_tags_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TagIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_messages_v1_applications__application_id__messages_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_v1_applications__application_id__messages_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__messages__SendIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    draft_v1_applications__application_id__messages_draft_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DraftIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_v1_messages_preview_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreviewIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_v1_messages__message_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                message_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    templates_v1_message_templates_get: {
        parameters: {
            query?: {
                kind?: string | null;
                channel?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_template_v1_message_templates_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_template_v1_message_templates__template_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_template_v1_message_templates__template_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_v1_candidates_get: {
        parameters: {
            query?: {
                q?: string | null;
                tag?: string | null;
                city?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_candidate_v1_candidates__candidate_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_v1_candidates__candidate_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_candidate_v1_candidates__candidate_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CandidatePatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_file_v1_candidates__candidate_id__files_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FileIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reparse_v1_candidates__candidate_id__reparse_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lookup_v1_candidates_lookup_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LookupIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    duplicates_v1_duplicates_get: {
        parameters: {
            query?: {
                status?: string;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dismiss_v1_duplicates__suggestion_id__dismiss_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                suggestion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    merge_v1_candidates__candidate_id__merge_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MergeIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    unmerge_v1_candidates__candidate_id__unmerge_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    data_export_v1_candidates__candidate_id__data_export_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                candidate_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_interviews_v1_interviews_get: {
        parameters: {
            query?: {
                mine?: boolean;
                job_id?: string | null;
                status?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_interview_v1_interviews_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InterviewIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_interview_v1_interviews__interview_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_interview_v1_interviews__interview_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InterviewPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_v1_interviews__interview_id__cancel_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["CancelIn"] | null;
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remind_v1_interviews__interview_id__remind_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    no_show_v1_interviews__interview_id__no_show_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    availability_v1_availability_get: {
        parameters: {
            query?: {
                interviewer_ids?: string;
                duration_min?: number;
                from?: string | null;
                to?: string | null;
                count?: number;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    scorecards_v1_interviews__interview_id__scorecards_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_scorecard_v1_interviews__interview_id__scorecards_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScorecardIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    edit_scorecard_v1_scorecards__scorecard_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                scorecard_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScorecardIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    debrief_v1_applications__application_id__debrief_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    kits_v1_interview_kits_get: {
        parameters: {
            query?: {
                job_id?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_kit_v1_interview_kits_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KitIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_kit_v1_interview_kits__kit_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                kit_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KitIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_v1_applications__application_id__offers_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OfferIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_offers_v1_offers_get: {
        parameters: {
            query?: {
                status?: string | null;
                                q?: string | null;
                job_id?: string | null;
                limit?: number;
                cursor?: string | null;
                                through?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_offer_v1_offers__offer_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_offer_v1_offers__offer_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OfferPatch"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_v1_offers__offer_id__preview_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    submit_v1_offers__offer_id__submit_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approve_v1_offers__offer_id__approve_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__offers__DecisionIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    request_changes_v1_offers__offer_id__request_changes_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__offers__DecisionIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_v1_offers__offer_id__send_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__offers__SendIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    withdraw_v1_offers__offer_id__withdraw_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WithdrawIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    record_response_v1_offers__offer_id__record_response_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                offer_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RecordIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    templates_v1_offer_templates_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_template_v1_offer_templates_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OfferTemplateIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_template_v1_offer_templates__template_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OfferTemplateIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pipelines_v1_pipelines_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_pipeline_v1_pipelines_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PipelineIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PipelineOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_pipeline_v1_pipelines__pipeline_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                pipeline_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PipelineOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_pipeline_v1_pipelines__pipeline_id__put: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path: {
                pipeline_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PipelineIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PipelineOut"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reasons_v1_rejection_reasons_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_reasons_v1_rejection_reasons_put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__settings__ReasonIn"][];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_settings_v1_settings_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_settings_v1_settings_patch: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                };
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approver_check_v1_settings_approvers_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reassign_approval_v1_approvals__approval_id__reassign_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReassignIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    saved_views_v1_saved_views_get: {
        parameters: {
            query?: {
                scope?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_view_v1_saved_views_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ViewIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_view_v1_saved_views__view_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                view_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_view_v1_saved_views__view_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                view_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ViewIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    holidays_v1_holidays_get: {
        parameters: {
            query?: {
                year?: number | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_holidays_v1_holidays_put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__settings__HolidayIn"][];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approvals_v1_approvals_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_draft_v1_action_drafts__draft_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_draft_v1_action_drafts__draft_id__execute_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": {
                    [key: string]: unknown;
                } | null;
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    discard_draft_v1_action_drafts__draft_id__discard_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mailbox_v1_mailbox_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_mailbox_v1_mailbox_put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MailboxIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    confirm_request_v1_action_drafts__draft_id__confirm_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_rules_v1_automation_rules_get: {
        parameters: {
            query?: {
                stage_id?: string | null;
                job_id?: string | null;
                scope?: string;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_rule_v1_automation_rules_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleSpec"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rule_options_v1_automation_rules_options_get: {
        parameters: {
            query?: {
                job_id?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    write_rule_v1_automation_rules_write_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SentenceIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    try_rule_v1_automation_rules_try_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleTryIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_rule_v1_automation_rules__rule_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                rule_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_rule_v1_automation_rules__rule_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                rule_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleSpec"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_rule_v1_automation_rules__rule_id__test_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                rule_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleTestIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rule_runs_v1_automation_runs_get: {
        parameters: {
            query?: {
                rule_id?: string | null;
                job_id?: string | null;
                application_id?: string | null;
                limit?: number;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_fields_v1_custom_fields_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                inactive?: boolean;
                scope?: string;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_field_v1_custom_fields_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FieldSpec"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    write_fields_v1_custom_fields_write_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SentenceIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    proposed_values_v1_custom_fields_proposed_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                limit?: number;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    patch_field_v1_custom_fields__field_id__patch: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                field_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FieldSpec"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    application_fields_v1_applications__application_id__fields_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_field_v1_applications__application_id__fields__field_id__put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
                field_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ValueIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_fields_v1_applications__application_id__fields_read_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    report_options_v1_report_builder_options_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_report_v1_report_builder_run_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportSpec"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    write_report_v1_report_builder_write_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SentenceIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    report_csv_v1_report_builder_csv_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportSpec"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    saved_reports_v1_saved_reports_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_report_v1_saved_reports_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_report_v1_saved_reports__report_id__put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                report_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReportIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_report_v1_saved_reports__report_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                report_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    next_steps_v1_me_next_steps_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                application_id?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hide_step_v1_me_next_steps_hide_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HideStep"];
            };
        };
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    earlier_applicants_v1_jobs__job_id__earlier_applicants_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    find_earlier_v1_jobs__job_id__earlier_applicants_find_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    draft_invitation_v1_jobs__job_id__earlier_applicants__row_id__draft_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
                row_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    invite_earlier_v1_jobs__job_id__earlier_applicants__row_id__invite_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
                row_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgainIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dismiss_earlier_v1_jobs__job_id__earlier_applicants__row_id__dismiss_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
                row_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    interviewers_v1_applications__application_id__interviewers_get: {
        parameters: {
            query?: {
                duration_min?: number;
                from?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pay_check_v1_applications__application_id__pay_check_get: {
        parameters: {
            query: {
                amount: number;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    funnel_v1_reports_funnel_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    time_to_hire_v1_reports_time_to_hire_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sources_v1_reports_sources_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    fairness_v1_reports_fairness_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stage_durations_v1_reports_stage_durations_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    team_activity_v1_reports_team_activity_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    jobs_report_v1_reports_jobs_get: {
        parameters: {
            query?: {
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    offers_v1_reports_offers_get: {
        parameters: {
            query?: {
                job_id?: string | null;
                from?: string | null;
                to?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_export_v1_exports_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExportIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_export_v1_exports__export_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                export_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_export_v1_exports__export_id__download_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                export_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_site_v1_careers_site_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_site_v1_careers_site_put: {
        parameters: {
            query?: never;
            header?: {
                "If-Match"?: string | null;
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CareersDraftIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_site_v1_careers_site_preview_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    add_domain_v1_careers_site_domains_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DomainIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    domain_status_v1_careers_site_domains__domain__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                domain: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_domain_v1_careers_site_domains__domain__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                domain: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_site_v1_careers_site_publish_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    site_versions_v1_careers_site_versions_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rollback_site_v1_careers_site_versions__version__rollback_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_retention_v1_privacy_retention_policy_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_retention_v1_privacy_retention_policy_put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RetentionIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dsr_list_v1_privacy_dsr_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    org_export_v1_privacy_org_export_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    webhooks_v1_webhooks_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_webhook_v1_webhooks_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WebhookIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_webhook_v1_webhooks__sub_id__delete: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                sub_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_webhook_v1_webhooks__sub_id__test_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                sub_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    webhook_deliveries_v1_webhooks__sub_id__deliveries_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                sub_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    referral_link_v1_jobs__job_id__referral_links_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReferralLinkIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    referrals_v1_referrals_get: {
        parameters: {
            query?: {
                job_id?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_referral_v1_referrals_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReferralIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    staff_upload_v1_uploads_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StaffUploadIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    imports_v1_imports_get: {
        parameters: {
            query?: {
                                q?: string | null;
                file_type?: ("csv" | "zip") | null;
                status?: ("active" | "complete" | "attention") | null;
                limit?: number;
                cursor?: string | null;
                                through?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_import_v1_imports_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ImportIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_import_v1_imports__batch_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    transfer_jobs_v1_transfers_jobs_get: {
        parameters: {
            query?: {
                                q?: string | null;
                limit?: number;
                cursor?: string | null;
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TransferJobPage"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    receive_transfer_v1_transfers_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__ecosystem__TransferIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TransferReceipt"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    transfer_status_v1_transfers_status_get: {
        parameters: {
            query: {
                application_id: string[];
            };
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    hire_handoff_v1_handoffs_hires__application_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                application_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    receive_project_v1_project_imports_niroo_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NirooProject"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectReceipt"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    project_status_v1_project_imports_niroo__hire_id__get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                hire_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectStatus"];
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    captcha_challenge_v1_public_captcha_get: {
        parameters: {
            query?: {
                mode?: string;
                locale?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sites_v1_public_sites_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    site_v1_public_sites__slug__get: {
        parameters: {
            query?: {
                preview?: string | null;
            };
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    site_by_host_v1_public_hosts__host__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                host: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    site_jobs_v1_public_sites__slug__jobs_get: {
        parameters: {
            query?: {
                city?: string | null;
                department?: string | null;
                employment_type?: string | null;
            };
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    site_feed_v1_public_sites__slug__feeds__name__get: {
        parameters: {
            query?: {
                preview?: boolean;
            };
            header?: never;
            path: {
                slug: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    site_job_v1_public_sites__slug__jobs__job_ref__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
                job_ref: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    public_job_v1_public_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_v1_public_jobs__job_id__uploads_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UploadIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_v1_public_jobs__job_id__apply_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ApplyIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    click_v1_public_tracking__code__click_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                code: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClickIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    portal_links_v1_public_portal_links_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PortalLinkIn"];
            };
        };
        responses: {
                        202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    portal_status_v1_public_applications__token__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    human_review_v1_public_applications__token__human_review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__public__ReasonIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    withdraw_v1_public_applications__token__withdraw_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    data_request_v1_public_applications__token__data_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DataRequestIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    slots_v1_public_applications__token__slots_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    book_v1_public_applications__token__slots__slot_id__book_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
                slot_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reschedule_v1_public_applications__token__interviews__interview_id__reschedule_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_interview_v1_public_applications__token__interviews__interview_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ics_v1_public_applications__token__interviews__interview_id__ics_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
                interview_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    offer_v1_public_applications__token__offer_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    offer_otp_v1_public_applications__token__offer_otp_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    accept_v1_public_applications__token__offer_accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AcceptIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decline_v1_public_applications__token__offer_decline_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclineIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    contact_v1_public_applications__token__contact_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ContactIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    self_id_v1_public_applications__token__self_id_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SelfIdIn"];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    portal_upload_v1_public_applications__token__uploads_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UploadIn"];
            };
        };
        responses: {
                        201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    tenant_health_v1_ops_tenants__tenant_id__health_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                tenant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reindex_v1_ops_tenants__tenant_id__reindex_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                tenant_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    replay_v1_ops_publications__publication_id__replay_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                publication_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    suspend_v1_ops_careers_sites__slug__suspend_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_v1_ops_careers_sites__slug__restore_post: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    screening_metrics_v1_ops_screening_metrics_get: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_holidays_v1_ops_holidays__jalali_year__put: {
        parameters: {
            query?: never;
            header?: {
                "x-resana-org"?: string | null;
            };
            path: {
                jalali_year: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["kadr_api__api__v1__ops__HolidayIn"][];
            };
        };
        responses: {
                        200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
                        422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
