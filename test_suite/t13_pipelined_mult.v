module pipelined_mult(
    input clk,
    input rst_n,
    input valid_in,
    input [15:0] a,
    input [15:0] b,
    input stall,
    output reg valid_out,
    output reg [31:0] result,
    output reg overflow,
    output reg busy
);
    reg valid_s1, valid_s2, valid_s3;
    reg [15:0] a_s1, b_s1;
    reg [31:0] partial_lo, partial_hi;
    reg [31:0] sum_s2;
    reg [31:0] product_s3;
    reg overflow_s3;

    reg [7:0] a_lo, a_hi, b_lo, b_hi;
    reg [15:0] pp0, pp1, pp2, pp3;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            valid_s1 <= 0; valid_s2 <= 0; valid_s3 <= 0;
            a_s1 <= 0; b_s1 <= 0;
            partial_lo <= 0; partial_hi <= 0;
            sum_s2 <= 0;
            product_s3 <= 0; overflow_s3 <= 0;
            valid_out <= 0; result <= 0; overflow <= 0;
            busy <= 0;
            a_lo <= 0; a_hi <= 0; b_lo <= 0; b_hi <= 0;
            pp0 <= 0; pp1 <= 0; pp2 <= 0; pp3 <= 0;
        end else if (!stall) begin
            valid_s1 <= valid_in;
            a_s1 <= a;
            b_s1 <= b;

            a_lo <= a_s1[7:0];
            a_hi <= a_s1[15:8];
            b_lo <= b_s1[7:0];
            b_hi <= b_s1[15:8];

            pp0 <= a_lo * b_lo;
            pp1 <= a_lo * b_hi;
            pp2 <= a_hi * b_lo;
            pp3 <= a_hi * b_hi;
            valid_s2 <= valid_s1;

            partial_lo <= pp0 + (pp1 << 8) + (pp2 << 8);
            partial_hi <= pp3 + (pp1 >> 8) + (pp2 >> 8);
            sum_s2 <= partial_lo;
            valid_s3 <= valid_s2;

            product_s3 <= sum_s2;
            overflow_s3 <= (|partial_hi);

            valid_out <= valid_s3;
            result <= product_s3;
            overflow <= overflow_s3;
            
            busy <= valid_s1 | valid_s2 | valid_s3;
        end else begin
            busy <= valid_s1 | valid_s2 | valid_s3;
        end
    end
endmodule