module c02_always_comb (
    input  logic [3:0] a,
    input  logic [3:0] b,
    output logic [3:0] y
);
    always_comb begin
        y = a ^ b;
    end
endmodule
