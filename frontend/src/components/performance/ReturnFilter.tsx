import type { ReturnOperator } from "@/types/stock";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { RETURN_OPERATORS } from "@/lib/performance";

export function ReturnFilter({
  operator,
  value,
  value2,
  onChange,
}: {
  operator: ReturnOperator;
  value: number;
  value2: number | null;
  onChange: (p: { operator: ReturnOperator; value: number; value2: number | null }) => void;
}) {
  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="r-op" className="text-xs text-muted-foreground">
          Return
        </Label>
        <Select
          value={operator}
          onValueChange={(v) =>
            onChange({
              operator: v as ReturnOperator,
              value,
              value2: v === "between" ? (value2 ?? value + 30) : null,
            })
          }
        >
          <SelectTrigger id="r-op" className="h-8 w-48 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {RETURN_OPERATORS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="r-v1" className="text-xs text-muted-foreground">
          {operator === "between" ? "From %" : "Value %"}
        </Label>
        <Input
          id="r-v1"
          type="number"
          step="any"
          value={value}
          onChange={(e) => onChange({ operator, value: Number(e.target.value), value2 })}
          className="h-8 w-24 font-mono text-sm"
        />
      </div>
      {operator === "between" && (
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="r-v2" className="text-xs text-muted-foreground">
            To %
          </Label>
          <Input
            id="r-v2"
            type="number"
            step="any"
            value={value2 ?? ""}
            onChange={(e) => onChange({ operator, value, value2: Number(e.target.value) })}
            className="h-8 w-24 font-mono text-sm"
          />
        </div>
      )}
    </div>
  );
}
