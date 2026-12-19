import Std

namespace Demo

/-- Doubling a natural number gives an even number. -/
theorem double_even (n : Nat) : (n + n) % 2 = 0 := by
  omega

end Demo
