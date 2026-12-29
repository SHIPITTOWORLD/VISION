import { describe, expect, it } from 'vitest';

import { wakeCommand, shouldAutoStartMic, transcriptStandbyHint } from './handsFree';

describe('shouldAutoStartMic', () => {
  const ready = {
    autoListen: true,
    tourOpen: false,
    onPhone: false,
    alreadyAttempted: false,
    micActive: false,
  };

  it('starts the mic when hands-free is enabled and nothing blocks it', () => {
    expect(shouldAutoStartMic(ready)).toBe(true);
  });

  it('stays off when hands-free is disabled', () => {
    expect(shouldAutoStartMic({ ...ready, autoListen: false })).toBe(false);
  });

  it('waits until the onboarding tour is closed', () => {
    expect(shouldAutoStartMic({ ...ready, tourOpen: true })).toBe(false);
  });

  it('does not auto-start on mobile phone view', () => {
    expect(shouldAutoStartMic({ ...ready, onPhone: true })).toBe(false);
  });

  it('does not re-start after the user already stopped it this session', () => {
    expect(shouldAutoStartMic({ ...ready, alreadyAttempted: true })).toBe(false);
  });

  it('skips when the microphone is already active', () => {
    expect(shouldAutoStartMic({ ...ready, micActive: true })).toBe(false);
  });
});

describe('transcriptStandbyHint', () => {
  it('explains Space and Hands-free when hands-free is off', () => {
    const hint = transcriptStandbyHint(false, false);
    expect(hint).toContain('Space');
    expect(hint).toContain('Hands-free');
  });

  it('tells the user they can speak anytime when hands-free is on without wake word', () => {
    const hint = transcriptStandbyHint(true, false);
    expect(hint).toContain('Hands-free is on');
    expect(hint).toContain('without pressing Space');
  });

  it('reminds the user to say Hey Vision when wake word is also enabled', () => {
    const hint = transcriptStandbyHint(true, true);
    expect(hint).toContain('Hands-free is on');
    expect(hint).toContain('Hey Vision');
  });
});

describe('voice sessions', () => {
  it('requires a leading wake phrase before a session', () => {
    expect(wakeCommand('a vision of the future', false)).toBeNull();
    expect(wakeCommand('Hey. Vision?', false)).toBe('');
    expect(wakeCommand('Vision, online.', false)).toBe('');
    expect(wakeCommand('Hey, Vision!', false)).toBe('');
    expect(wakeCommand('Hey Vision, read my mail', false)).toBe('read my mail');
    expect(wakeCommand('what is computer vision?', true)).toBe('what is computer vision?');
  });
});
