import { formatDateTimeJst } from "./PatientSearchPanel";
import type { CareEvent, PatientHistory } from "./schemas";

type ClinicalHeader = Pick<
  PatientHistory,
  "allergies" | "adverse_reactions" | "concomitant_medications" | "has_ongoing_precaution"
>;

export function medicationNames(entries: PatientHistory["concomitant_medications"]): string[] {
  return (entries ?? []).map(({ brand_name, generic_name, ingredient_name }) =>
    [
      ...new Set([brand_name, generic_name, ingredient_name].map((v) => v.trim()).filter(Boolean)),
    ].join(" / "),
  );
}

function clinicalFields(profile: ClinicalHeader) {
  return [
    { label: "アレルギー", values: profile.allergies },
    { label: "副作用", values: profile.adverse_reactions },
    { label: "併用薬", values: medicationNames(profile.concomitant_medications) },
    { label: "継続的留意点", values: profile.has_ongoing_precaution ? ["あり"] : [] },
  ];
}

export function CurrentClinicalProfile({ profile }: { profile: ClinicalHeader }) {
  return (
    <section aria-label="現在の頭書き">
      <h2>現在の頭書き</h2>
      <dl>
        {clinicalFields(profile).map(({ label, values }) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{values.length > 0 ? values.join("、") : "なし"}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function ClinicalProfileDifference({
  event,
  current,
}: {
  event: CareEvent;
  current: ClinicalHeader;
}) {
  const snapshot = event.clinical_profile_snapshot;
  let result: React.ReactNode;
  if (!event.confirmed_at) {
    result = <p>確定時に指導当時の頭書きスナップショットが保存されます。</p>;
  } else if (!snapshot) {
    result = (
      <p>
        この記録には指導当時の頭書きスナップショットが保存されていないため、現在頭書きとの差分を表示できません。
      </p>
    );
  } else {
    const previous = new Map(clinicalFields(snapshot).map(({ label, values }) => [label, values]));
    const fields = clinicalFields(current).map(({ label, values }) => {
      const before = new Set(previous.get(label));
      const after = new Set(values);
      return {
        label,
        added: [...after].filter((item) => !before.has(item)),
        removed: [...before].filter((item) => !after.has(item)),
        unchanged: [...after].filter((item) => before.has(item)),
      };
    });
    result = (
      <>
        <p>指導当時の取得日時: {formatDateTimeJst(snapshot.captured_at)}</p>
        {fields.some(({ added, removed }) => added.length > 0 || removed.length > 0) ? (
          <dl>
            {fields.map(({ label, added, removed, unchanged }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {added.map((item) => (
                    <div key={item}>追加: {item}</div>
                  ))}
                  {removed.map((item) => (
                    <div key={item}>削除: {item}</div>
                  ))}
                  {unchanged.map((item) => (
                    <div key={item}>変更なし: {item}</div>
                  ))}
                  {!added.length && !removed.length && !unchanged.length ? "変更なし" : null}
                </dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>指導当時から現在まで頭書きに変更はありません。</p>
        )}
      </>
    );
  }
  return (
    <section aria-label="指導当時の頭書きとの差分">
      <h2>指導当時の頭書きとの差分</h2>
      {result}
    </section>
  );
}
