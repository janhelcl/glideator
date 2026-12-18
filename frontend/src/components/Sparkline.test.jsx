import React from 'react';
import { render, screen } from '@testing-library/react';
import Sparkline from './Sparkline';

it('shows coverage and distinguishes missing estimates from zero', () => {
  render(<Sparkline dailyProbabilities={[
    { date: '2026-08-01', probability: null, source: 'unavailable' },
    { date: '2026-08-02', probability: 0, source: 'historical' },
  ]} />);
  expect(screen.getByText('1/2 days')).toBeInTheDocument();
  expect(screen.getByTitle('2026-08-01: No data')).toBeInTheDocument();
  expect(screen.getByTitle('2026-08-02: 0% (historical)')).toBeInTheDocument();
});
