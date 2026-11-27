-- Generated from core/seed.py; regenerate with: python -m core.seed > db/seed.sql
insert into groups (group_id, name, leader_member_id, lang) values ('g_sakhi_01', 'Sakhi Sutra SHG', 'm_savitha', 'kn');
insert into members (member_id, group_id, name, lang, role, capacity_per_day, skills, join_code) values
  ('m_savitha', 'g_sakhi_01', 'Savitha', 'kn', 'leader', 6, '{stitching}', '4821'),
  ('m_kavya', 'g_sakhi_01', 'Kavya', 'kn', 'member', 6, '{stitching}', '3907'),
  ('m_lakshmi', 'g_sakhi_01', 'Lakshmi', 'kn', 'member', 4, '{stitching}', '5163'),
  ('m_meena', 'g_sakhi_01', 'Meena', 'kn', 'member', 4, '{stitching}', '2748'),
  ('m_roopa', 'g_sakhi_01', 'Roopa', 'kn', 'member', 4, '{stitching}', '6290'),
  ('m_shanthi', 'g_sakhi_01', 'Shanthi', 'kn', 'member', 4, '{stitching}', '1835'),
  ('m_asha', 'g_sakhi_01', 'Asha', 'kn', 'member', 4, '{stitching}', '7412'),
  ('m_geetha', 'g_sakhi_01', 'Geetha', 'kn', 'member', 4, '{stitching}', '9056'),
  ('m_pushpa', 'g_sakhi_01', 'Pushpa', 'kn', 'member', 4, '{stitching}', '3374'),
  ('m_rekha', 'g_sakhi_01', 'Rekha', 'kn', 'member', 4, '{stitching}', '8629'),
  ('m_sunitha', 'g_sakhi_01', 'Sunitha', 'kn', 'member', 4, '{stitching}', '4597'),
  ('m_bhagya', 'g_sakhi_01', 'Bhagya', 'kn', 'member', 2, '{stitching}', '6018');
