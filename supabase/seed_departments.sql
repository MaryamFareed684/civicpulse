-- Starter departments (values match the "department" enum in contracts.md).
-- Safe to re-run.
insert into public.departments (code, name, description) values
  ('roads',               'Roads and Highways',     'Potholes, broken roads, speed breakers, footpaths'),
  ('sanitation',          'Sanitation',             'Garbage collection, street cleaning, waste dumping'),
  ('water',               'Water Supply',           'Water leaks, burst pipes, no water, low pressure'),
  ('electricity',         'Electricity',            'Streetlights, poles, transformers, power cables'),
  ('sewerage',            'Sewerage and Drainage',  'Overflowing sewers, blocked drains, open manholes'),
  ('environment',         'Environment',            'Waste burning, industrial smoke, noise, pollution'),
  ('disaster_management', 'Disaster Management',    'Floods, rescue, relief and emergency response'),
  ('other',               'Other / Unclear',        'Anything that does not fit another department')
on conflict (code) do update
  set name = excluded.name, description = excluded.description;
