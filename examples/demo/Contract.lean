import Double

set_option autoImplicit false
example : ∀ n : Nat, (n + n) % 2 = 0 := @Demo.double_even
#print axioms Demo.double_even
