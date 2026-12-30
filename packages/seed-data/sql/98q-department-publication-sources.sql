-- Staff publication uses official links without registering a collector feed.
INSERT INTO department_notice_sources
    (source_id, issuer, allowed_hosts, department_ids, taluka_ids,
     enabled, allow_auto_resolution, source_kind)
VALUES
    ('department-electricity', 'Mahavitaran', ARRAY['mahadiscom.in', 'www.mahadiscom.in'],
     ARRAY['D005'], ARRAY[]::text[], true, true, 'OFFICIAL'),
    ('department-nwcmc-water', 'Nanded Waghala City Municipal Corporation',
     ARRAY['nwcmc.gov.in', 'www.nwcmc.gov.in'], ARRAY['D002'], ARRAY['T015'],
     true, true, 'OFFICIAL')
ON CONFLICT (source_id) DO NOTHING;
