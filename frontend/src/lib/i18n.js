/** English UI strings — warm, clear, everyday language with zero jargon. */

export const UI_STRINGS = {
  en: {
    nav: {
      home: 'Emergency',
      map: 'Hospitals',
      triage: 'First aid',
      ice: 'Medical card',
      benchmarks: 'Test results',
      facility: 'Hospital inbox',
      admin: 'Coordinator',
      login: 'Sign in',
      logout: 'Sign out',
      registerFacility: 'Add hospital',
      more: 'More',
    },
    home: {
      title: 'Road emergency help',
      sub: 'Send an SMS alert without internet, follow calm first-aid steps, or find an open hospital ready for serious injuries.',
      sosBtn: 'Send SOS',
      sosSub: 'Shares your map link, injuries, and blood group in one short text message — works without internet.',
      guideBtn: 'First aid',
      mapBtn: 'Hospitals',
      offlineNote: 'Works without internet',
    },
    offlineBanner: 'No internet — first-aid steps and text-message alerts still work.',
    smsTitle: 'Emergency text message',
    smsSendBtn: 'Open SMS app',
    smsCopyBtn: 'Copy text',
    smsCopied: 'Copied',
    flagLabels: {
      UNC: 'Unconscious',
      NBR: 'Not breathing',
      BLD: 'Heavy bleeding',
      SPN: 'Neck or spine pain',
      BRN: 'Burn',
      FRC: 'Broken bone',
      TRP: 'Trapped in vehicle',
      FIR: 'Fire or fuel leak',
      CHD: 'Child injured',
    },
    mechLabels: {
      '2W': 'Two-wheeler',
      '4W': 'Car',
      HV: 'Bus or truck',
      PED: 'Pedestrian',
      OTH: 'Other',
    },
    sevLabels: {
      CR: 'Critical',
      MD: 'Serious',
      MN: 'Minor',
    },
  },
};

export const EMERGENCY_NUMBERS = [
  { key: 'erss', num: '112', label: 'Emergency' },
  { key: 'ambulance', num: '108', label: 'Ambulance' },
  { key: 'nhai', num: '1033', label: 'Highway' },
  { key: 'police', num: '100', label: 'Police' },
  { key: 'fire', num: '101', label: 'Fire' },
];
