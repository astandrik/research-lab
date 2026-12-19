import Trial

namespace Demo

theorem shift_even (n : Nat) : (n + n + 2) % 2 = 0 := by
  rw [Nat.add_mod, Demo.double_even]

end Demo
