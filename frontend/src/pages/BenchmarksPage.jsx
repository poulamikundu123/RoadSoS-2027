import React, { useEffect, useState } from 'react';
import { Warning } from '@phosphor-icons/react';
import { apiRequest } from '../lib/api';
import { PLAIN_FAILURE_LIMITS, SCENARIO_INFO, humanizeCode } from '../lib/labels';

export default function BenchmarksPage() {
  const [data, setData] = useState(null);

  useEffect(() => {
    apiRequest('/api/benchmarks')
      .then((d) => setData(d))
      .catch(() => setData(null));
  }, []);

  const res = data?.results;
  const crash = res?.crash_detector;
  const codec = res?.sms_codec;
  const triage = res?.triage_protocols;
  const routing = res?.capability_routing;

  return (
    <div className="page-wrap wide">
      <div className="page-header">
        <span className="tag tag-amber" style={{ alignSelf: 'flex-start' }}>Honest results</span>
        <h1 className="page-title">Test results and known limits</h1>
        <p className="lead">
          What worked well in our offline checks, plus every situation where the app can make mistakes.
        </p>
      </div>

      <div className="stack">
        {res ? (
          <>
            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="micro">Fits in 1 text</div>
                <div className="kpi-value green">{Math.round(codec.single_sms_rate * 100)}%</div>
                <div className="meta" style={{ fontSize: 12 }}>Longest test: {codec.max_septets_observed} of 160 chars</div>
              </div>
              <div className="kpi-card">
                <div className="micro">Crashes caught</div>
                <div className="kpi-value green">{Math.round(crash.recall * 100)}%</div>
                <div className="meta" style={{ fontSize: 12 }}>{crash.tp} of {crash.tp + crash.fn} test crashes (recall)</div>
              </div>
              <div className="kpi-card">
                <div className="micro">Real vs. false alerts</div>
                <div className="kpi-value red">{Math.round(crash.precision * 100)}%</div>
                <div className="meta" style={{ fontSize: 12 }}>{crash.fp} false alarms (precision)</div>
              </div>
              <div className="kpi-card">
                <div className="micro">First-aid checks</div>
                <div className="kpi-value green">{Math.round(triage.critical_recall * 100)}%</div>
                <div className="meta" style={{ fontSize: 12 }}>All {triage.total_checks} safety checks passed</div>
              </div>
            </div>

            <div className="notice notice-amber row" style={{ alignItems: 'flex-start', gap: 10 }}>
              <Warning size={17} weight="bold" style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <div>
                <strong>Simulated motion tests:</strong> These sensor scores come from computer-modeled bump patterns, not real car crashes. We included dropped phones and rough gravel on purpose so you can see why the 15-second cancel screen matters.
              </div>
            </div>

            <div className="stack-sm">
              <h2 className="section-title">How each test scenario behaved</h2>
              <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="crash-scen-cap">
                <table className="data-table">
                  <caption id="crash-scen-cap" className="sr-only">Crash detection test results by scenario</caption>
                  <thead>
                    <tr>
                      <th>Situation</th>
                      <th>Should alert?</th>
                      <th>Triggered</th>
                      <th>Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(crash.per_scenario).map(([name, row]) => {
                      const isFpRisk = !row.expected_crash && row.triggered > 0;
                      const label = SCENARIO_INFO[name]?.label || humanizeCode(name);
                      return (
                        <tr key={name}>
                          <th>{label}</th>
                          <td data-label="Should alert?">{row.expected_crash ? 'Yes' : 'No'}</td>
                          <td data-label="Triggered" className="mono">{row.triggered} / {row.runs}</td>
                          <td data-label="Rate">
                            <span className={`tag mono ${isFpRisk ? 'tag-red' : 'tag-green'}`}>
                              {Math.round(row.rate * 100)}%
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="stack-sm">
              <div className="row-between">
                <h2 className="section-title">Hospital matching test</h2>
                {routing.status === 'completed' && (
                  <span className="tag tag-green">
                    {routing.secondary_transfers_avoided} of {routing.sample_points} sent to a better-equipped hospital ({Math.round(routing.avoidance_rate * 100)}%)
                  </span>
                )}
              </div>
              {routing.status === 'skipped_no_facilities_seeded' ? (
                <div className="card-recessed">
                  <p className="meta" style={{ margin: 0 }}>
                    No approved hospitals are loaded yet — this test runs once hospitals are added.
                  </p>
                </div>
              ) : (
                <>
                  <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="routing-corridor-cap">
                    <table className="data-table">
                      <caption id="routing-corridor-cap" className="sr-only">
                        Hospital matching test results by area
                      </caption>
                      <thead>
                        <tr>
                          <th>Area tested</th>
                          <th>Test spots</th>
                          <th>Sent to better hospital</th>
                          <th>Share</th>
                          <th>Extra drive time</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(routing.per_region || {}).map(([key, row]) => {
                          const labels = {
                            odisha_nh16: 'Odisha NH-16 (40 km)',
                            malda_40km: 'Malda (40 km)',
                            siliguri_40km: 'Siliguri (40 km)',
                          };
                          return (
                            <tr key={key}>
                              <th>{labels[key] || humanizeCode(key)}</th>
                              <td data-label="Test spots" className="mono">{row.sample_points}</td>
                              <td data-label="Sent to better hospital" className="mono">
                                {row.secondary_transfers_avoided} / {row.sample_points}
                              </td>
                              <td data-label="Share">
                                <span className="tag tag-green mono">{Math.round(row.avoidance_rate * 100)}%</span>
                              </td>
                              <td data-label="Extra drive time" className="mono">+{row.avg_extra_eta_min} min</td>
                            </tr>
                          );
                        })}
                        <tr>
                          <th>All areas ({routing.verified_facilities} hospitals)</th>
                          <td data-label="Test spots" className="mono">{routing.sample_points}</td>
                          <td data-label="Sent to better hospital" className="mono">
                            {routing.secondary_transfers_avoided} / {routing.sample_points}
                          </td>
                          <td data-label="Share">
                            <span className="tag tag-green mono">{Math.round(routing.avoidance_rate * 100)}%</span>
                          </td>
                          <td data-label="Extra drive time" className="mono">+{routing.avg_extra_eta_min} min</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <p className="meta" style={{ fontSize: 12 }}>
                    Tested with sample serious crashes (unconscious + heavy bleeding) placed near smaller rural clinics. Extra drive times are rough estimates from road distance, not live traffic.
                  </p>
                </>
              )}
            </div>
          </>
        ) : (
          <div className="card-recessed">Loading test results...</div>
        )}

        <div className="stack-sm">
          <h2 className="section-title">Real-world limits</h2>
          <div className="table-wrap" tabIndex={0} role="region" aria-labelledby="fail-mat-cap">
            <table className="data-table">
              <caption id="fail-mat-cap" className="sr-only">Known real-world limits and how we handle them</caption>
              <thead>
                <tr>
                  <th>Situation</th>
                  <th>What can go wrong</th>
                  <th>How we help</th>
                </tr>
              </thead>
              <tbody>
                {(data?.failure_matrix || []).map((f) => {
                  const plain = PLAIN_FAILURE_LIMITS[f.condition] || f;
                  return (
                    <tr key={f.condition}>
                      <th>{plain.condition}</th>
                      <td data-label="What can go wrong">{plain.limitation}</td>
                      <td data-label="How we help">{plain.mitigation}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="meta" style={{ fontSize: 12 }}>
          Credits: OpenStreetMap contributors · Leaflet · Phosphor Icons · Public WHO, ICRC, and Red Cross first-aid guidance.
        </div>
      </div>
    </div>
  );
}
