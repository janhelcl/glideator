import React, { useState } from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import TripPlannerControls from './TripPlannerControls';
import { DEFAULT_PLANNER_STATE } from '../types/ui-state';

vi.mock('../api', () => ({ fetchAllTags: async () => [] }));
vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({ profile: { home_lat: 50, home_lon: 14 } }),
}));

function Planner() {
  const [state, setState] = useState({
    ...DEFAULT_PLANNER_STATE,
    distance: { ...DEFAULT_PLANNER_STATE.distance, enabled: true },
  });
  return (
    <>
      <TripPlannerControls state={state} setState={setState} />
      <output>{JSON.stringify(state.distance)}</output>
    </>
  );
}

const distance = () => JSON.parse(screen.getByRole('status').textContent);
const getPosition = vi.fn();

beforeEach(() => {
  getPosition.mockReset();
  vi.stubGlobal('navigator', Object.create(window.navigator, {
    geolocation: { value: { getCurrentPosition: getPosition } },
  }));
  render(<Planner />);
  fireEvent.click(screen.getByRole('button', { name: 'Distance' }));
});

afterEach(() => vi.unstubAllGlobals());

it('waits for an explicit retry after denial and then uses current coordinates', () => {
  act(() => getPosition.mock.calls[0][1]({ code: 1, PERMISSION_DENIED: 1 }));
  expect(getPosition).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole('button', { name: 'Use current location' }));
  expect(getPosition).toHaveBeenCalledTimes(2);
  act(() => getPosition.mock.calls[1][0]({ coords: { latitude: 0, longitude: 11 } }));
  expect(distance().coords).toEqual({ latitude: 0, longitude: 11 });
  expect(getPosition).toHaveBeenCalledTimes(2);
});

it('keeps the radius disabled when a pending location arrives', () => {
  fireEvent.click(screen.getByRole('button', { name: 'Disable' }));
  act(() => getPosition.mock.calls[0][0]({ coords: { latitude: 48, longitude: 11 } }));
  expect(distance().enabled).toBe(false);
});

it('keeps home as the origin when a pending location arrives', () => {
  fireEvent.click(screen.getByTestId('HomeIcon'));
  act(() => getPosition.mock.calls[0][0]({ coords: { latitude: 48, longitude: 11 } }));
  expect(distance().coords).toEqual({ latitude: 50, longitude: 14 });
});

it('does not reuse stale coordinates after a failed refresh', () => {
  act(() => getPosition.mock.calls[0][0]({ coords: { latitude: 48, longitude: 11 } }));
  fireEvent.click(screen.getByRole('button', { name: 'Use current location' }));
  act(() => getPosition.mock.calls[1][1]({ code: 1, PERMISSION_DENIED: 1 }));
  expect(distance().coords).toBeNull();
  expect(getPosition).toHaveBeenCalledTimes(2);
});
