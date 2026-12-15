INSERT INTO catalog.items (id, tenant, state, visible, "displayName", "bodyText", kind, namespace, popular, "createdAt", "updatedAt", stars, downloads)
SELECT i+10,'east','published',true,'Guide '||i,CASE WHEN i%200=0 THEN 'quartz' ELSE 'notes' END,'docs','dryv.tools',i%23,i,i,i%80,i%90 FROM generate_series(1,20000) i;
ANALYZE catalog.items;
